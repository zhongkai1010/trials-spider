"""CDE 药品名称收集 run 模块.

从 spider-cde.db 各 CDE 业务表按药品维度写入
trials-spider-drug.db 的 trials_drug_name 表。

流程（一表一步，不含 cde_communication）：
1. 加载配置和初始化
2. cde_accept
3. cde_accept_review
4. cde_review_new
5. cde_review_supplement
6. cde_review_direct
7. cde_priority
8. cde_breakthrough
9. cde_default
10. cde_conditional
11. cde_market_drug
12. cde_chemical_drug
13. 汇总结果
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, ClassVar

from sqlalchemy import func, select

from common.base_worker import BaseWorker
from common.company_split import split_company_names
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import (
    CDEAccept,
    CDEAcceptReview,
    CDEBreakthrough,
    CDEChemicalDrug,
    CDEConditional,
    CDEDefault,
    CDEMarketDrug,
    CDEPriority,
    CDEReviewDirect,
    CDEReviewNew,
    CDEReviewSupplement,
)
from database.repositories.cde.cde_accept import CDEAcceptRepository
from database.repositories.drug.trials_drug_name import TrialsDrugNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

UpsertRecord = dict[str, Any]
RecordBuilder = Callable[..., list[UpsertRecord]]


@dataclass
class CdeDrugConfig(DatabaseConfig):
    """[cde] CDE 药品名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    upsert_batch_size: int = 1000
    cde_db_path: str = ""


class CdeDrugWorker(BaseWorker):
    """CDE 药品名称收集 Worker。

    从 CDE 各业务表按序号区间多线程分片读取，
    拆分企业名称后 upsert 到 trials_drug_name；
    按 (name, third_party_id, source, company_name) 判重。
    """

    SECTION: ClassVar[str] = "cde"

    # 各源表事件类型标签，用于 event_summary 前缀，便于排查来源语义
    _EVENT_LABELS: ClassVar[dict[str, str]] = {
        "cde_accept": "受理",
        "cde_accept_review": "审评进度",
        "cde_review_new": "新报公示",
        "cde_review_supplement": "补充资料任务公示",
        "cde_review_direct": "直接行政审批公示",
        "cde_priority": "优先审评",
        "cde_breakthrough": "突破性治疗",
        "cde_default": "默示许可",
        "cde_conditional": "附条件批准",
        "cde_market_drug": "上市药品",
        "cde_chemical_drug": "上市化学药品",
    }

    def load_config(self) -> Any:
        """加载 [cde] 配置节点.

        Returns:
            CdeDrugConfig 实例，含 thread_count / cde_db_path 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="CDE药品名称收集")
        filename = self.config.get(self.section, "log_filename", fallback="drug.cde.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        upsert_batch_size = self.config.getint(self.section, "upsert_batch_size", fallback=1000)
        cde_db_path = self.config.get(self.section, "cde_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  CDE 数据库路径: {}", cde_db_path)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  upsert 批量大小: {}", max(1, upsert_batch_size))
        return CdeDrugConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            upsert_batch_size=max(1, upsert_batch_size),
            cde_db_path=cde_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """Worker 主流程（一表一步）.

        Returns:
            标准结果 dict，含 total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_db_path = self.require_str(cfg.cde_db_path, "cde_db_path")

        agg = {"inserted": 0, "skipped": 0, "error": 0}

        # 11 张含药品/品种名称的 CDE 源表（cde_communication 无药品字段，跳过）
        table_steps: list[tuple[int, str, type[Any], RecordBuilder]] = [
            (2, "cde_accept", CDEAccept, CdeDrugWorker._build_accept_records),
            (3, "cde_accept_review", CDEAcceptReview, CdeDrugWorker._build_accept_review_records),
            (4, "cde_review_new", CDEReviewNew, CdeDrugWorker._build_review_new_records),
            (5, "cde_review_supplement", CDEReviewSupplement, CdeDrugWorker._build_review_supplement_records),
            (6, "cde_review_direct", CDEReviewDirect, CdeDrugWorker._build_review_direct_records),
            (7, "cde_priority", CDEPriority, CdeDrugWorker._build_priority_records),
            (8, "cde_breakthrough", CDEBreakthrough, CdeDrugWorker._build_breakthrough_records),
            (9, "cde_default", CDEDefault, CdeDrugWorker._build_default_records),
            (10, "cde_conditional", CDEConditional, CdeDrugWorker._build_consultation_records),
            (11, "cde_market_drug", CDEMarketDrug, CdeDrugWorker._build_market_drug_records),
            (12, "cde_chemical_drug", CDEChemicalDrug, CdeDrugWorker._build_chemical_drug_records),
        ]

        for step_no, table_name, model_cls, builder in table_steps:
            build_kwargs: dict[str, Any] = {}
            if table_name == "cde_default":
                # 默示许可事件日期需关联 cde_accept 预计算
                with self.step(step_no, f"同步 {table_name}（预计算默示许可事件日期）"):
                    build_kwargs["default_event_date_map"] = _build_default_event_date_map(cde_db_path)
                    step_stats = self._sync_source_table(
                        cfg,
                        cde_db_path,
                        model_cls,
                        builder,
                        table_name,
                        build_kwargs=build_kwargs,
                    )
            else:
                with self.step(step_no, f"同步 {table_name}"):
                    step_stats = self._sync_source_table(
                        cfg,
                        cde_db_path,
                        model_cls,
                        builder,
                        table_name,
                        build_kwargs=build_kwargs,
                    )
            for key in agg:
                agg[key] += step_stats.get(key, 0)

        with self.step(13, "汇总结果", end_division=False):
            total = agg["inserted"] + agg["skipped"] + agg["error"]
            self.logger.info(
                "  总计: total={} inserted={} skipped={} error={}",
                total,
                agg["inserted"],
                agg["skipped"],
                agg["error"],
            )

        total = agg["inserted"] + agg["skipped"] + agg["error"]
        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _sync_source_table(
        self,
        cfg: CdeDrugConfig,
        cde_db_path: str,
        model_cls: type[Any],
        build_records: RecordBuilder,
        table_name: str,
        *,
        build_kwargs: dict[str, Any] | None = None,
    ) -> dict[str, int]:
        """同步单张 CDE 源表到 trials_drug_name.

        Args:
            cfg: worker 配置
            cde_db_path: CDE 源库路径
            model_cls: ORM 模型类
            build_records: 行转 upsert 记录的静态方法
            table_name: 源表名（日志与 source 字段）
            build_kwargs: 传给 build_records 的额外参数

        Returns:
            {inserted, skipped, error} 统计
        """
        kwargs = build_kwargs or {}
        try:
            init_db(DatabaseConfig(database_path=cde_db_path))
            with get_session_local()() as session:
                total_rows = session.execute(select(func.count()).select_from(model_cls)).scalar() or 0
        except Exception as exc:
            raise DatabaseError(
                f"查询 {table_name} 失败",
                context={"cde_db_path": cde_db_path, "table": table_name},
                cause=exc,
            ) from exc

        self.logger.info("  记录总数: {}", total_rows)
        if total_rows <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
        self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
        results = self._run_thread_collect(
            cfg,
            task_ranges,
            cde_db_path,
            model_cls,
            build_records,
            table_name,
            kwargs,
        )
        step_agg = self.aggregate_thread_results(results)
        self.logger.info(
            "  {} 完成: inserted={} skipped={} error={}",
            table_name,
            step_agg["inserted"],
            step_agg["skipped"],
            step_agg["error"],
        )
        return step_agg

    def _run_thread_collect(
        self,
        cfg: CdeDrugConfig,
        task_ranges: list[tuple[int, int]],
        cde_db_path: str,
        model_cls: type[Any],
        build_records: RecordBuilder,
        table_name: str,
        build_kwargs: dict[str, Any],
    ) -> list[dict[str, int]]:
        """在线程池中提交各序号区间的 _process_range 任务.

        Args:
            cfg: worker 配置
            task_ranges: 序号区间列表
            cde_db_path: CDE 源库路径
            model_cls: ORM 模型类
            build_records: 行转 upsert 记录方法
            table_name: 源表名
            build_kwargs: 传给 build_records 的额外参数

        Returns:
            各线程返回的 {inserted, skipped, error} 统计列表
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CdeDrugWorker._process_range,
                start,
                end,
                idx,
                cfg,
                cde_db_path,
                model_cls,
                build_records,
                table_name,
                build_kwargs,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _fetch_source_rows_by_index(
        read_session: Any,
        model_cls: type[Any],
        start_idx: int,
        limit: int,
    ) -> list[Any]:
        """按 id 排序后的行序号区间读取源表（避免大 OFFSET 全表扫描）."""
        start_id = read_session.query(model_cls.id).order_by(model_cls.id).offset(start_idx).limit(1).scalar()
        if start_id is None:
            return []
        return read_session.query(model_cls).filter(model_cls.id >= start_id).order_by(model_cls.id).limit(limit).all()

    @staticmethod
    def _flush_upsert_batch(
        repo: TrialsDrugNameRepository,
        pending: list[UpsertRecord],
        stats: dict[str, int],
        cfg: CdeDrugConfig,
    ) -> None:
        """将待写入批次提交到目标库并累加统计."""
        if not pending:
            return
        stats["inserted"] += repo.batch_upsert_records(
            pending,
            max_retries=max(1, cfg.db_max_retries),
            retry_delay=max(0.0, cfg.db_retry_delay),
        )
        pending.clear()

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CdeDrugConfig,
        cde_db_path: str,
        model_cls: type[Any],
        build_records: RecordBuilder,
        table_name: str,
        build_kwargs: dict[str, Any],
        logger: Logger,
        position: int = 0,
        worker_name: str = "CDE药品收集",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理单个序号区间：读源表 → 组装药品记录 → upsert 目标库.

        Args:
            start_idx: 区间起始序号（含）
            end_idx: 区间结束序号（含）
            thread_id: 线程编号
            cfg: worker 配置
            cde_db_path: CDE 源库路径
            model_cls: ORM 模型类
            build_records: 行转 upsert 记录方法
            table_name: 源表名
            build_kwargs: 传给 build_records 的额外参数
            logger: 日志记录器
            position: tqdm 位置
            worker_name: 进度条前缀名
            pbar_lock: tqdm 更新锁

        Returns:
            {inserted, skipped, error} 统计
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1
        pending: list[UpsertRecord] = []
        batch_size = max(1, cfg.upsert_batch_size)

        try:
            with session_scope(DatabaseConfig(database_path=cde_db_path)) as read_session, session_scope(cfg) as write_session:
                repo = TrialsDrugNameRepository(write_session)
                rows = CdeDrugWorker._fetch_source_rows_by_index(read_session, model_cls, start_idx, limit)
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{worker_name}-{table_name}-线程{thread_id}[{start_idx}-{end_idx}]",
                    unit="条",
                    position=position,
                    leave=False,
                )
                for row in rows:
                    upsert_records = build_records(row, **build_kwargs)
                    if not upsert_records:  # 本行无有效药品名
                        stats["skipped"] += 1
                        with _lock:
                            pbar.update(1)
                        continue

                    pending.extend(upsert_records)
                    if len(pending) >= batch_size:  # 达到批量阈值后写入目标库
                        CdeDrugWorker._flush_upsert_batch(repo, pending, stats, cfg)
                    with _lock:
                        pbar.update(1)
                CdeDrugWorker._flush_upsert_batch(repo, pending, stats, cfg)
                with _lock:
                    pbar.close()
            logger.info(
                "  线程{}[{}]: inserted={} skipped={}",
                thread_id,
                table_name,
                stats["inserted"],
                stats["skipped"],
            )
        except Exception as exc:
            logger.exception(
                "CDE_DRUG 线程{}[{}] 处理失败: start={} end={}, error={}",
                thread_id,
                table_name,
                start_idx,
                end_idx,
                exc,
            )
            stats["error"] += 1
        return stats

    @staticmethod
    def _is_valid_drug_name(raw: str) -> bool:
        """判断药品名称是否有效.

        Args:
            raw: 原始药品名称

        Returns:
            True 表示可写入 trials_drug_name
        """
        name = (raw or "").strip().strip("'").strip("/").strip()
        if not name or name in ("-", "无") or name.upper() == "N/A":
            return False
        if name.count("-") >= 2:
            return False
        return True

    @staticmethod
    def _str_or_none(value: Any) -> str | None:
        """将值转为非空字符串，否则返回 None.

        Args:
            value: 任意字段值

        Returns:
            非空字符串或 None
        """
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @staticmethod
    def _join_summary(parts: list[Any]) -> str:
        """将非空字段拼接为事件摘要.

        Args:
            parts: 待拼接字段列表

        Returns:
            以 `` | `` 连接的事件摘要
        """
        summary_parts = [str(x).strip() for x in parts if x is not None and str(x).strip()]
        return " | ".join(summary_parts)

    @staticmethod
    def _make_drug_record(
        *,
        source: str,
        name: str,
        third_party_id: Any,
        event_date: Any = None,
        summary_parts: list[Any] | None = None,
        drug_type: Any = None,
        dosage_form: Any = None,
        specification: Any = None,
        registration_class: Any = None,
        company_name: Any = None,
    ) -> UpsertRecord | None:
        """组装单条 upsert 记录；名称或 third_party_id 无效时返回 None.

        Args:
            source: 来源表名
            name: 药品名称
            third_party_id: 第三方唯一 ID
            event_date: 事件日期
            summary_parts: 事件摘要字段列表
            drug_type: 药品类型
            dosage_form: 剂型
            specification: 规格
            registration_class: 注册分类
            company_name: 已拆分后的单个企业名称

        Returns:
            upsert 记录字典，或 None
        """
        if not CdeDrugWorker._is_valid_drug_name(name):
            return None
        tpid = CdeDrugWorker._str_or_none(third_party_id)
        if not tpid:
            return None

        clean_name = (name or "").strip()
        label = CdeDrugWorker._EVENT_LABELS.get(source, source)
        parts = [label, *(summary_parts or [])]
        company = CdeDrugWorker._str_or_none(company_name)
        return {
            "name": clean_name,
            "third_party_id": tpid,
            "source": source,
            "category": classify_name(clean_name),
            "drug_type": CdeDrugWorker._str_or_none(drug_type),
            "dosage_form": CdeDrugWorker._str_or_none(dosage_form),
            "specification": CdeDrugWorker._str_or_none(specification),
            "registration_class": CdeDrugWorker._str_or_none(registration_class),
            "company_name": company,
            "company_clean_name": company,
            "event_date": CdeDrugWorker._str_or_none(event_date),
            "event_summary": CdeDrugWorker._join_summary(parts),
        }

    @staticmethod
    def _make_drug_records(
        *,
        source: str,
        name: str,
        third_party_id: Any,
        event_date: Any = None,
        summary_parts: list[Any] | None = None,
        drug_type: Any = None,
        dosage_form: Any = None,
        specification: Any = None,
        registration_class: Any = None,
        company_name: Any = None,
    ) -> list[UpsertRecord]:
        """按拆分后的企业名称生成 upsert 记录列表.

        原始 ``company_name`` 若包含多个企业，则除 ``company_name`` 外其余字段相同；
        拆分结果去重后若仅一个企业，则只写入一条。
        """
        companies = split_company_names(str(company_name or ""))
        if not companies:
            rec = CdeDrugWorker._make_drug_record(
                source=source,
                name=name,
                third_party_id=third_party_id,
                event_date=event_date,
                summary_parts=summary_parts,
                drug_type=drug_type,
                dosage_form=dosage_form,
                specification=specification,
                registration_class=registration_class,
                company_name=None,
            )
            return [rec] if rec else []

        records: list[UpsertRecord] = []
        for comp in companies:
            rec = CdeDrugWorker._make_drug_record(
                source=source,
                name=name,
                third_party_id=third_party_id,
                event_date=event_date,
                summary_parts=summary_parts,
                drug_type=drug_type,
                dosage_form=dosage_form,
                specification=specification,
                registration_class=registration_class,
                company_name=comp,
            )
            if rec:
                records.append(rec)
        return records

    @staticmethod
    def _build_accept_records(row: CDEAccept) -> list[UpsertRecord]:
        """cde_accept 行转 upsert 记录."""
        return CdeDrugWorker._make_drug_records(
            source="cde_accept",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=getattr(row, "acceptance_date", None),
            drug_type=getattr(row, "drug_type", None),
            registration_class=getattr(row, "registration_class", None),
            company_name=getattr(row, "company_name", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "application_type", None),
                getattr(row, "acceptance_date", None),
            ],
        )

    @staticmethod
    def _build_accept_review_records(row: CDEAcceptReview) -> list[UpsertRecord]:
        """cde_accept_review 行转 upsert 记录."""
        return CdeDrugWorker._make_drug_records(
            source="cde_accept_review",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=getattr(row, "acceptance_date", None),
            drug_type=getattr(row, "drug_type", None),
            registration_class=getattr(row, "registration_class", None),
            company_name=getattr(row, "company_name", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "application_type", None),
                getattr(row, "acceptance_date", None),
            ],
        )

    @staticmethod
    def _build_review_new_records(row: CDEReviewNew) -> list[UpsertRecord]:
        """cde_review_new 行转 upsert 记录."""
        review_task_class = getattr(row, "review_task_class", "") or ""
        event_label = f"审评新报任务公示-{review_task_class}" if review_task_class else "新报公示"
        return CdeDrugWorker._make_drug_records(
            source="cde_review_new",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "accept_id", None),
            event_date=getattr(row, "center_entry_time", None),
            drug_type=getattr(row, "drug_type", None),
            company_name=getattr(row, "company_name", None),
            summary_parts=[
                event_label,
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "category", None),
                getattr(row, "review_status", None),
                getattr(row, "publicity_type", None),
                getattr(row, "center_entry_time", None),
            ],
        )

    @staticmethod
    def _build_review_supplement_records(row: CDEReviewSupplement) -> list[UpsertRecord]:
        """cde_review_supplement 行转 upsert 记录."""
        return CdeDrugWorker._make_drug_records(
            source="cde_review_supplement",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "accept_id", None),
            event_date=getattr(row, "task_start_time", None),
            drug_type=getattr(row, "drug_type", None),
            company_name=getattr(row, "company_name", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "review_status", None),
                getattr(row, "publicity_type", None),
                getattr(row, "task_start_time", None),
                getattr(row, "review_department", None),
            ],
        )

    @staticmethod
    def _build_review_direct_records(row: CDEReviewDirect) -> list[UpsertRecord]:
        """cde_review_direct 行转 upsert 记录."""
        return CdeDrugWorker._make_drug_records(
            source="cde_review_direct",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "accept_id", None),
            event_date=getattr(row, "acceptance_date", None),
            drug_type=getattr(row, "drug_type", None),
            company_name=getattr(row, "company_name", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "publicity_type", None),
                getattr(row, "acceptance_date", None),
            ],
        )

    @staticmethod
    def _build_priority_records(row: CDEPriority) -> list[UpsertRecord]:
        """cde_priority 行转 upsert 记录."""
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        return CdeDrugWorker._make_drug_records(
            source="cde_priority",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "prid_code", None),
            event_date=event_date,
            drug_type=getattr(row, "drug_type", None),
            dosage_form=getattr(row, "dosage_form", None),
            specification=getattr(row, "specification", None),
            company_name=getattr(row, "registrant", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "status", None),
                getattr(row, "indication", None),
                getattr(row, "is_rare_disease", None),
                getattr(row, "reason", None),
            ],
        )

    @staticmethod
    def _build_breakthrough_records(row: CDEBreakthrough) -> list[UpsertRecord]:
        """cde_breakthrough 行转 upsert 记录."""
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        return CdeDrugWorker._make_drug_records(
            source="cde_breakthrough",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=getattr(row, "bcnid_code", None),
            event_date=event_date,
            drug_type=getattr(row, "drug_type", None),
            company_name=getattr(row, "registrant", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "bcnid_code", None),
                getattr(row, "indication", None),
                getattr(row, "is_rare_disease", None),
                getattr(row, "reason", None),
            ],
        )

    @staticmethod
    def _build_default_records(
        row: CDEDefault,
        default_event_date_map: dict[str, str] | None = None,
    ) -> list[UpsertRecord]:
        """cde_default 行转 upsert 记录."""
        accept_id = getattr(row, "accept_id", None) or ""
        date_map = default_event_date_map or {}
        event_date = date_map.get(str(accept_id).strip()) if accept_id else None
        return CdeDrugWorker._make_drug_records(
            source="cde_default",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=accept_id or getattr(row, "nid_code", None),
            event_date=event_date,
            drug_type=getattr(row, "drug_type", None),
            registration_class=getattr(row, "registration_class", None),
            company_name=getattr(row, "applicant_name", None),
            summary_parts=[
                accept_id,
                getattr(row, "acceptid_code", None),
                getattr(row, "nid_code", None),
                getattr(row, "indication", None),
                event_date,
            ],
        )

    @staticmethod
    def _build_consultation_records(row: CDEConditional) -> list[UpsertRecord]:
        """cde_conditional 行转 upsert 记录（品种名称 → name）."""
        return CdeDrugWorker._make_drug_records(
            source="cde_conditional",
            name=getattr(row, "variety_name", "") or "",
            third_party_id=getattr(row, "id", None),
            event_date=getattr(row, "conditional_approval_date", None),
            company_name=getattr(row, "marketing_authorization_holder", None),
            summary_parts=[
                getattr(row, "indication", None),
                getattr(row, "conditional_study_years", None),
                getattr(row, "certificate_validity", None),
                getattr(row, "variety_status", None),
            ],
        )

    @staticmethod
    def _build_market_drug_records(row: CDEMarketDrug) -> list[UpsertRecord]:
        """cde_market_drug 行转 upsert 记录（drgnamecn → name）."""
        event_date = getattr(row, "public_notice_date", None) or getattr(row, "createddate", None)
        return CdeDrugWorker._make_drug_records(
            source="cde_market_drug",
            name=getattr(row, "drgnamecn", "") or "",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=event_date,
            drug_type=getattr(row, "drug_type", None),
            registration_class=getattr(row, "registerkind", None),
            company_name=getattr(row, "companys", None),
            summary_parts=[
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "public_notice_date", None),
                getattr(row, "createddate", None),
            ],
        )

    @staticmethod
    def _build_chemical_drug_records(row: CDEChemicalDrug) -> list[UpsertRecord]:
        """cde_chemical_drug 行转 upsert 记录.

        上市许可持有人按 ``split_company_names`` 拆分；每个企业分别写入通用名，
        商品名与通用名不同时再各写一条。
        """
        id_code = getattr(row, "id_code", None)
        event_date = getattr(row, "approval_date", None)
        holder_raw = getattr(row, "marketing_authorization_holder", "") or ""
        base_summary = [
            getattr(row, "approval_number", None),
            getattr(row, "active_ingredient", None),
            getattr(row, "inclusion_category", None),
            getattr(row, "marketing_status", None),
            getattr(row, "manufacturer", None),
        ]

        companies = split_company_names(holder_raw)
        if not companies:
            companies = [None]

        product_name = getattr(row, "product_name", "") or ""
        generic_name = getattr(row, "drug_name", "") or ""

        records: list[UpsertRecord] = []
        for comp in companies:
            records.extend(
                CdeDrugWorker._make_drug_records(
                    source="cde_chemical_drug",
                    name=generic_name,
                    third_party_id=id_code,
                    event_date=event_date,
                    drug_type=None,
                    dosage_form=getattr(row, "dosage_form", None),
                    specification=getattr(row, "strength", None),
                    company_name=comp,
                    summary_parts=[*base_summary, "通用名"],
                )
            )
            if product_name.strip() and product_name.strip() != generic_name.strip():
                records.extend(
                    CdeDrugWorker._make_drug_records(
                        source="cde_chemical_drug",
                        name=product_name,
                        third_party_id=id_code,
                        event_date=event_date,
                        dosage_form=getattr(row, "dosage_form", None),
                        specification=getattr(row, "strength", None),
                        company_name=comp,
                        summary_parts=[*base_summary, "商品名", f"通用名:{generic_name}"],
                    )
                )
        return records


def _build_default_event_date_map(cde_db_path: str) -> dict[str, str]:
    """查询 cde_accept，为 cde_default 的 accept_id 计算 acceptance_date + 60 天.

    Args:
        cde_db_path: CDE 源库路径

    Returns:
        accept_id -> 默示许可事件日期 的映射
    """
    init_db(DatabaseConfig(database_path=cde_db_path))
    with get_session_local()() as session:
        default_rows = session.query(CDEDefault.accept_id).all()
        accept_ids = {(row[0] or "").strip() for row in default_rows}
        accept_ids = {aid for aid in accept_ids if aid}
        if not accept_ids:
            return {}

        accept_repo = CDEAcceptRepository(session)
        accept_date_map = accept_repo.get_acceptance_date_map(list(accept_ids))

    result: dict[str, str] = {}
    for aid, date_str in accept_date_map.items():
        try:
            dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
            result[aid] = (dt + timedelta(days=60)).strftime("%Y-%m-%d")
        except (ValueError, IndexError):
            pass
    return result


if __name__ == "__main__":
    CdeDrugWorker.main()

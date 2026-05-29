"""CDE 药品名称收集 run 模块.

从 spider-cde.db 各 CDE 业务表按药品维度写入
trials-spider.db 的 trials_drug_name 表。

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
10. cde_consultation
11. cde_market_drug
12. cde_chemical_drug
13. 汇总结果
"""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, ClassVar, Dict, List, Optional, Tuple, Type

from sqlalchemy import func, select

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.str_utils import classify_name
from common.tqdm import create_tqdm
from databse import get_session_local, init_db, session_scope
from databse.models import (
    CDEAccept,
    CDEAcceptReview,
    CDEBreakthrough,
    CDEChemicalDrug,
    CDEConsultation,
    CDEDefault,
    CDEMarketDrug,
    CDEPriority,
    CDEReviewDirect,
    CDEReviewNew,
    CDEReviewSupplement,
)
from databse.repositories.trials_drug_name import TrialsDrugNameRepository
from databse.types import DatabaseConfig
from databse.utils import load_database_config

UpsertRecord = Dict[str, Any]
RecordBuilder = Callable[..., List[UpsertRecord]]


@dataclass
class CdeDrugConfig(DatabaseConfig):
    """[cde] CDE 药品名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    cde_db_path: str = ""


class CdeDrugWorker(BaseWorker):
    """CDE 药品名称收集 Worker。

    从 CDE 各业务表按序号区间多线程分片读取，
    组装药品字段后 upsert 到 trials_drug_name。
    """

    SECTION: ClassVar[str] = "cde"

    # 各源表事件类型标签，用于 event_summary 前缀，便于排查来源语义
    _EVENT_LABELS: ClassVar[Dict[str, str]] = {
        "cde_accept": "受理",
        "cde_accept_review": "审评进度",
        "cde_review_new": "新报公示",
        "cde_review_supplement": "补充资料任务公示",
        "cde_review_direct": "直接行政审批公示",
        "cde_priority": "优先审评",
        "cde_breakthrough": "突破性治疗",
        "cde_default": "默示许可",
        "cde_consultation": "附条件批准",
        "cde_market_drug": "上市药品",
        "cde_chemical_drug": "上市化学药品",
    }

    def load_config(self) -> Any:
        """加载 [cde] 和 [drug] 配置节点.

        Returns:
            CdeDrugConfig 实例，含 thread_count / cde_db_path 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde"
        name = self.config.get(sec, "name", fallback="CDE药品名称收集")
        filename = self.config.get(sec, "log_filename", fallback="drug.cde.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        cde_db_path = self.config.get("drug", "cde_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  CDE 数据库路径: %s", cde_db_path)
        return CdeDrugConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cde_db_path=cde_db_path,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        """Worker 主流程（一表一步）.

        Returns:
            标准结果 dict，含 total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_db_path = self.require_str(cfg.cde_db_path, "cde_db_path")

        agg = {"inserted": 0, "skipped": 0, "error": 0}

        # 11 张含药品/品种名称的 CDE 源表（cde_communication 无药品字段，跳过）
        table_steps: List[tuple[int, str, Type[Any], RecordBuilder]] = [
            (2, "cde_accept", CDEAccept, CdeDrugWorker._build_accept_records),
            (3, "cde_accept_review", CDEAcceptReview, CdeDrugWorker._build_accept_review_records),
            (4, "cde_review_new", CDEReviewNew, CdeDrugWorker._build_review_new_records),
            (5, "cde_review_supplement", CDEReviewSupplement, CdeDrugWorker._build_review_supplement_records),
            (6, "cde_review_direct", CDEReviewDirect, CdeDrugWorker._build_review_direct_records),
            (7, "cde_priority", CDEPriority, CdeDrugWorker._build_priority_records),
            (8, "cde_breakthrough", CDEBreakthrough, CdeDrugWorker._build_breakthrough_records),
            (9, "cde_default", CDEDefault, CdeDrugWorker._build_default_records),
            (10, "cde_consultation", CDEConsultation, CdeDrugWorker._build_consultation_records),
            (11, "cde_market_drug", CDEMarketDrug, CdeDrugWorker._build_market_drug_records),
            (12, "cde_chemical_drug", CDEChemicalDrug, CdeDrugWorker._build_chemical_drug_records),
        ]

        for step_no, table_name, model_cls, builder in table_steps:
            build_kwargs: Dict[str, Any] = {}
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
                "  总计: total=%d inserted=%d skipped=%d error=%d",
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
        model_cls: Type[Any],
        build_records: RecordBuilder,
        table_name: str,
        *,
        build_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, int]:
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

        self.logger.info("  记录总数: %d", total_rows)
        if total_rows <= 0:
            return {"inserted": 0, "skipped": 0, "error": 0}

        task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
        self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))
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
            "  %s 完成: inserted=%d skipped=%d error=%d",
            table_name,
            step_agg["inserted"],
            step_agg["skipped"],
            step_agg["error"],
        )
        return step_agg

    def _run_thread_collect(
        self,
        cfg: CdeDrugConfig,
        task_ranges: List[Tuple[int, int]],
        cde_db_path: str,
        model_cls: Type[Any],
        build_records: RecordBuilder,
        table_name: str,
        build_kwargs: Dict[str, Any],
    ) -> List[Dict[str, int]]:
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
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CdeDrugConfig,
        cde_db_path: str,
        model_cls: Type[Any],
        build_records: RecordBuilder,
        table_name: str,
        build_kwargs: Dict[str, Any],
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "CDE药品收集",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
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

        try:
            with session_scope(cde_db_path) as read_session, session_scope(cfg.database_path) as write_session:
                repo = TrialsDrugNameRepository(write_session)
                rows = (
                    read_session.query(model_cls)
                    .order_by(model_cls.id)
                    .offset(start_idx)
                    .limit(limit)
                    .all()
                )
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{worker_name}-{table_name}-线程{thread_id}[{start_idx}-{end_idx}]",
                    unit="条",
                    position=position,
                    leave=False,
                )
                for row in rows:
                    upsert_records = build_records(row, **build_kwargs)
                    if not upsert_records:
                        stats["skipped"] += 1
                        with _lock:
                            pbar.update(1)
                        continue

                    for rec in upsert_records:
                        ok = repo.upsert(
                            name=rec["name"],
                            third_party_id=rec["third_party_id"],
                            source=rec["source"],
                            category=rec.get("category"),
                            drug_type=rec.get("drug_type"),
                            dosage_form=rec.get("dosage_form"),
                            specification=rec.get("specification"),
                            registration_class=rec.get("registration_class"),
                            company_name=rec.get("company_name"),
                            event_date=rec.get("event_date"),
                            event_summary=rec.get("event_summary"),
                        )
                        if ok:
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    with _lock:
                        pbar.update(1)
                with _lock:
                    pbar.close()
            logger.info(
                "  线程%s[%s]: inserted=%d skipped=%d",
                thread_id,
                table_name,
                stats["inserted"],
                stats["skipped"],
            )
        except Exception as exc:
            logger.error(
                "CDE_DRUG 线程%s[%s] 处理失败: start=%d end=%d, error=%s",
                thread_id,
                table_name,
                start_idx,
                end_idx,
                exc,
                exc_info=True,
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
    def _str_or_none(value: Any) -> Optional[str]:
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
    def _join_summary(parts: List[Any]) -> str:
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
        summary_parts: Optional[List[Any]] = None,
        drug_type: Any = None,
        dosage_form: Any = None,
        specification: Any = None,
        registration_class: Any = None,
        company_name: Any = None,
    ) -> Optional[UpsertRecord]:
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
            company_name: 企业名称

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
        return {
            "name": clean_name,
            "third_party_id": tpid,
            "source": source,
            "category": classify_name(clean_name),
            "drug_type": CdeDrugWorker._str_or_none(drug_type),
            "dosage_form": CdeDrugWorker._str_or_none(dosage_form),
            "specification": CdeDrugWorker._str_or_none(specification),
            "registration_class": CdeDrugWorker._str_or_none(registration_class),
            "company_name": CdeDrugWorker._str_or_none(company_name),
            "event_date": CdeDrugWorker._str_or_none(event_date),
            "event_summary": CdeDrugWorker._join_summary(parts),
        }

    @staticmethod
    def _build_accept_records(row: CDEAccept) -> List[UpsertRecord]:
        """cde_accept 行转 upsert 记录."""
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_accept_review_records(row: CDEAcceptReview) -> List[UpsertRecord]:
        """cde_accept_review 行转 upsert 记录."""
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_review_new_records(row: CDEReviewNew) -> List[UpsertRecord]:
        """cde_review_new 行转 upsert 记录."""
        review_task_class = getattr(row, "review_task_class", "") or ""
        event_label = f"审评新报任务公示-{review_task_class}" if review_task_class else "新报公示"
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_review_supplement_records(row: CDEReviewSupplement) -> List[UpsertRecord]:
        """cde_review_supplement 行转 upsert 记录."""
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_review_direct_records(row: CDEReviewDirect) -> List[UpsertRecord]:
        """cde_review_direct 行转 upsert 记录."""
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_priority_records(row: CDEPriority) -> List[UpsertRecord]:
        """cde_priority 行转 upsert 记录."""
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_breakthrough_records(row: CDEBreakthrough) -> List[UpsertRecord]:
        """cde_breakthrough 行转 upsert 记录."""
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_default_records(
        row: CDEDefault,
        default_event_date_map: Optional[Dict[str, str]] = None,
    ) -> List[UpsertRecord]:
        """cde_default 行转 upsert 记录."""
        accept_id = getattr(row, "accept_id", None) or ""
        date_map = default_event_date_map or {}
        event_date = date_map.get(str(accept_id).strip()) if accept_id else None
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_consultation_records(row: CDEConsultation) -> List[UpsertRecord]:
        """cde_consultation 行转 upsert 记录（品种名称 → name）."""
        rec = CdeDrugWorker._make_drug_record(
            source="cde_consultation",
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
        return [rec] if rec else []

    @staticmethod
    def _build_market_drug_records(row: CDEMarketDrug) -> List[UpsertRecord]:
        """cde_market_drug 行转 upsert 记录（drgnamecn → name）."""
        event_date = getattr(row, "public_notice_date", None) or getattr(row, "createddate", None)
        rec = CdeDrugWorker._make_drug_record(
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
        return [rec] if rec else []

    @staticmethod
    def _build_chemical_drug_records(row: CDEChemicalDrug) -> List[UpsertRecord]:
        """cde_chemical_drug 行转 upsert 记录.

        通用名写一条；商品名与通用名不同时另写一条（同 third_party_id，不同 name）。
        """
        id_code = getattr(row, "id_code", None)
        event_date = getattr(row, "approval_date", None)
        company_name = getattr(row, "marketing_authorization_holder", None)
        base_summary = [
            getattr(row, "approval_number", None),
            getattr(row, "active_ingredient", None),
            getattr(row, "inclusion_category", None),
            getattr(row, "marketing_status", None),
            getattr(row, "manufacturer", None),
        ]

        records: List[UpsertRecord] = []
        generic_rec = CdeDrugWorker._make_drug_record(
            source="cde_chemical_drug",
            name=getattr(row, "drug_name", "") or "",
            third_party_id=id_code,
            event_date=event_date,
            drug_type=None,
            dosage_form=getattr(row, "dosage_form", None),
            specification=getattr(row, "strength", None),
            company_name=company_name,
            summary_parts=[*base_summary, "通用名"],
        )
        if generic_rec:
            records.append(generic_rec)

        product_name = getattr(row, "product_name", "") or ""
        generic_name = getattr(row, "drug_name", "") or ""
        if product_name.strip() and product_name.strip() != generic_name.strip():
            product_rec = CdeDrugWorker._make_drug_record(
                source="cde_chemical_drug",
                name=product_name,
                third_party_id=id_code,
                event_date=event_date,
                dosage_form=getattr(row, "dosage_form", None),
                specification=getattr(row, "strength", None),
                company_name=company_name,
                summary_parts=[*base_summary, "商品名", f"通用名:{generic_name}"],
            )
            if product_rec:
                records.append(product_rec)
        return records


def _build_default_event_date_map(cde_db_path: str) -> Dict[str, str]:
    """查询 cde_accept，为 cde_default 的 accept_id 计算 acceptance_date + 60 天.

    Args:
        cde_db_path: CDE 源库路径

    Returns:
        accept_id -> 默示许可事件日期 的映射
    """
    init_db(DatabaseConfig(database_path=cde_db_path))
    with get_session_local()() as session:
        default_rows = session.query(CDEDefault).all()
        accept_ids = {(getattr(r, "accept_id", "") or "").strip() for r in default_rows}
        accept_ids = {aid for aid in accept_ids if aid}
        if not accept_ids:
            return {}

        accept_rows = session.query(CDEAccept).all()
        accept_date_map: Dict[str, str] = {}
        for row in accept_rows:
            aid = (getattr(row, "accept_id", "") or "").strip()
            date_val = (getattr(row, "acceptance_date", "") or "").strip()
            if aid and date_val and aid in accept_ids:
                accept_date_map[aid] = date_val

    result: Dict[str, str] = {}
    for aid, date_str in accept_date_map.items():
        try:
            dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
            result[aid] = (dt + timedelta(days=60)).strftime("%Y-%m-%d")
        except (ValueError, IndexError):
            pass
    return result

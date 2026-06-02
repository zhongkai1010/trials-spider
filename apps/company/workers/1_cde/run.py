"""CDE 公司名称收集 run 模块.

从 spider-cde.db 各 CDE 业务表按企业维度写入
trials-spider.db 的 trials_company_name 表。

流程（一表一步）：
1. 加载配置和初始化
2. cde_accept
3. cde_accept_review
4. cde_review_new
5. cde_review_supplement
6. cde_review_direct
7. cde_communication
8. cde_priority
9. cde_breakthrough
10. cde_default
11. cde_consultation
12. cde_market_drug
13. cde_chemical_drug
14. 汇总结果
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
    CDECommunication,
    CDEConsultation,
    CDEDefault,
    CDEMarketDrug,
    CDEPriority,
    CDEReviewDirect,
    CDEReviewNew,
    CDEReviewSupplement,
)
from databse.repositories.trials_company_name import TrialsCompanyNameRepository
from databse.types import DatabaseConfig
from databse.utils import load_database_config

UpsertRecord = Dict[str, Any]
RecordBuilder = Callable[..., List[UpsertRecord]]


@dataclass
class CdeCompanyConfig(DatabaseConfig):
    """[cde] CDE 公司名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8
    upsert_batch_size: int = 1000
    cde_db_path: str = ""


class CdeCompanyWorker(BaseWorker):
    """CDE 公司名称收集 Worker。

    从 CDE 各业务表按序号区间多线程分片读取，
    拆分企业名称后批量 upsert 到 trials_company_name；
    按 (third_party_id, source) 判重，``is_manual=0`` 时更新名称与分类/事件字段。
    """

    SECTION: ClassVar[str] = "cde"

    _SOURCE_META: ClassVar[Dict[str, tuple[str, str]]] = {
        "cde_accept": ("受理", "申请企业"),
        "cde_accept_review": ("审评进度", "申请企业"),
        "cde_review_new": ("新报公示", "申请企业"),
        "cde_review_supplement": ("补充资料任务公示", "申请企业"),
        "cde_review_direct": ("直接行政审批公示", "申请企业"),
        "cde_communication": ("沟通交流", "申请单位"),
        "cde_priority": ("优先审评", "注册申请人"),
        "cde_breakthrough": ("突破性治疗", "注册申请人"),
        "cde_consultation": ("附条件批准", "上市许可持有人"),
        "cde_default": ("默示许可", "申请人"),
        "cde_market_drug": ("上市药品", "企业"),
        "cde_chemical_drug": ("上市化学药品", "企业"),
    }

    def load_config(self) -> Any:
        """加载 [cde] 和 [company] 配置节点.

        Returns:
            CdeCompanyConfig 实例，含 thread_count / cde_db_path 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde"
        name = self.config.get(sec, "name", fallback="CDE公司名称收集")
        filename = self.config.get(sec, "log_filename", fallback="company.cde.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        upsert_batch_size = self.config.getint(sec, "upsert_batch_size", fallback=1000)
        cde_db_path = self.config.get("company", "cde_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  CDE 数据库路径: %s", cde_db_path)
            self.logger.info("  并发线程数: %d", max(1, thread_count))
            self.logger.info("  upsert 批量大小: %d", max(1, upsert_batch_size))
        return CdeCompanyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            upsert_batch_size=max(1, upsert_batch_size),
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

        table_steps: List[tuple[int, str, Type[Any], RecordBuilder]] = [
            (2, "cde_accept", CDEAccept, CdeCompanyWorker._build_accept_records),
            (3, "cde_accept_review", CDEAcceptReview, CdeCompanyWorker._build_accept_review_records),
            (4, "cde_review_new", CDEReviewNew, CdeCompanyWorker._build_review_new_records),
            (5, "cde_review_supplement", CDEReviewSupplement, CdeCompanyWorker._build_review_supplement_records),
            (6, "cde_review_direct", CDEReviewDirect, CdeCompanyWorker._build_review_direct_records),
            (7, "cde_communication", CDECommunication, CdeCompanyWorker._build_communication_records),
            (8, "cde_priority", CDEPriority, CdeCompanyWorker._build_priority_records),
            (9, "cde_breakthrough", CDEBreakthrough, CdeCompanyWorker._build_breakthrough_records),
            (10, "cde_default", CDEDefault, CdeCompanyWorker._build_default_records),
            (11, "cde_consultation", CDEConsultation, CdeCompanyWorker._build_consultation_records),
            (12, "cde_market_drug", CDEMarketDrug, CdeCompanyWorker._build_market_drug_records),
            (13, "cde_chemical_drug", CDEChemicalDrug, CdeCompanyWorker._build_chemical_drug_records),
        ]

        default_event_dates: Dict[str, str] = {}

        for step_no, table_name, model_cls, builder in table_steps:
            build_kwargs: Dict[str, Any] = {}
            if table_name == "cde_default":
                with self.step(step_no, f"同步 {table_name}（预计算默示许可事件日期）"):
                    default_event_dates = CdeCompanyWorker._build_default_event_date_map(cde_db_path)
                    build_kwargs["default_event_date_map"] = default_event_dates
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

        with self.step(14, "汇总结果", end_division=False):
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
        cfg: CdeCompanyConfig,
        cde_db_path: str,
        model_cls: Type[Any],
        build_records: RecordBuilder,
        table_name: str,
        *,
        build_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, int]:
        """同步单张 CDE 源表到 trials_company_name.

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
        cfg: CdeCompanyConfig,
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
                CdeCompanyWorker._process_range,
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
        model_cls: Type[Any],
        start_idx: int,
        limit: int,
    ) -> List[Any]:
        """按 id 排序后的行序号区间读取源表（避免大 OFFSET 全表扫描）.

        先用 ``OFFSET start_idx LIMIT 1`` 定位起始 id，再 ``id >= start_id LIMIT limit`` 拉取本段数据。

        Args:
            read_session: 源库只读会话
            model_cls: ORM 模型类
            start_idx: 区间起始行序号（从 0 起，按 id 升序）
            limit: 本段行数上限

        Returns:
            本段 ORM 实体列表
        """
        start_id = (
            read_session.query(model_cls.id)
            .order_by(model_cls.id)
            .offset(start_idx)
            .limit(1)
            .scalar()
        )
        if start_id is None:
            return []
        return (
            read_session.query(model_cls)
            .filter(model_cls.id >= start_id)
            .order_by(model_cls.id)
            .limit(limit)
            .all()
        )

    @staticmethod
    def _flush_upsert_batch(
        repo: TrialsCompanyNameRepository,
        pending: List[UpsertRecord],
        stats: Dict[str, int],
        cfg: CdeCompanyConfig,
    ) -> None:
        """将待写入批次提交到目标库并累加统计.

        经 ``TrialsCompanyNameRepository.batch_upsert`` 按 (third_party_id, source)
        插入或更新；已存在且 ``is_manual=1`` 的记录不覆盖。

        Args:
            repo: 目标库 Repository
            pending: 待 upsert 记录列表（调用后清空）
            stats: 线程统计 dict，就地更新 inserted
            cfg: 数据库配置（含锁重试参数）
        """
        if not pending:
            return
        stats["inserted"] += repo.batch_upsert(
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
        cfg: CdeCompanyConfig,
        cde_db_path: str,
        model_cls: Type[Any],
        build_records: RecordBuilder,
        table_name: str,
        build_kwargs: Dict[str, Any],
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "CDE公司收集",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理单个序号区间：读源表 → 拆分企业名 → upsert 目标库.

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
        pending: List[UpsertRecord] = []
        batch_size = max(1, cfg.upsert_batch_size)

        try:
            with session_scope(cde_db_path) as read_session, session_scope(cfg.database_path) as write_session:
                repo = TrialsCompanyNameRepository(write_session)
                rows = CdeCompanyWorker._fetch_source_rows_by_index(
                    read_session,
                    model_cls,
                    start_idx,
                    limit,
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

                    pending.extend(upsert_records)
                    if len(pending) >= batch_size:
                        CdeCompanyWorker._flush_upsert_batch(repo, pending, stats, cfg)
                    with _lock:
                        pbar.update(1)
                CdeCompanyWorker._flush_upsert_batch(repo, pending, stats, cfg)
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
                "CDE_COMPANY 线程%s[%s] 处理失败: start=%d end=%d, error=%s",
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
    def _split_companies(raw: str) -> List[str]:
        """按 ``;`` 拆分企业名称，过滤无效值.

        Args:
            raw: 原始企业名称字段，可能含多个企业

        Returns:
            去重后的有效企业名称列表
        """
        if not raw:
            return []
        parts = raw.split(";")
        seen: set[str] = set()
        result: List[str] = []
        for part in parts:
            name = part.strip().strip("'").strip("/").strip()
            if not name or name in ("-", "无") or name.upper() == "N/A":
                continue
            if name.count("-") >= 2:
                continue
            if name in seen:
                continue
            seen.add(name)
            result.append(name)
        return result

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
    def _build_company_records(
        raw_company: str,
        *,
        source: str,
        third_party_id: Any,
        event_date: Any,
        summary_parts: List[Any],
    ) -> List[UpsertRecord]:
        """将含多企业的原始字段拆分为 upsert 记录.

        Args:
            raw_company: 原始企业名称
            source: 来源表名
            third_party_id: 第三方唯一 ID
            event_date: 事件日期
            summary_parts: 事件摘要字段列表

        Returns:
            upsert 记录列表
        """
        tpid = CdeCompanyWorker._str_or_none(third_party_id)
        if not tpid:
            return []

        companies = CdeCompanyWorker._split_companies(raw_company)
        if not companies:
            return []

        event_summary = CdeCompanyWorker._join_summary(summary_parts)
        event_date_str = CdeCompanyWorker._str_or_none(event_date)
        records: List[UpsertRecord] = []
        for name in companies:
            records.append(
                {
                    "name": name,
                    "third_party_id": tpid,
                    "source": source,
                    "category": classify_name(name),
                    "event_date": event_date_str,
                    "event_summary": event_summary,
                }
            )
        return records

    @staticmethod
    def _build_accept_records(row: CDEAccept) -> List[UpsertRecord]:
        """cde_accept 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_accept"]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "company_name", "") or "",
            source="cde_accept",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=getattr(row, "acceptance_date", None),
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "application_type", None),
                getattr(row, "registration_class", None),
                getattr(row, "acceptance_date", None),
            ],
        )

    @staticmethod
    def _build_accept_review_records(row: CDEAcceptReview) -> List[UpsertRecord]:
        """cde_accept_review 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_accept_review"]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "company_name", "") or "",
            source="cde_accept_review",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=getattr(row, "acceptance_date", None),
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "application_type", None),
                getattr(row, "registration_class", None),
                getattr(row, "acceptance_date", None),
            ],
        )

    @staticmethod
    def _build_review_new_records(row: CDEReviewNew) -> List[UpsertRecord]:
        """cde_review_new 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_review_new"]
        review_task_class = getattr(row, "review_task_class", "") or ""
        event_type = f"审评新报任务公示-{review_task_class}" if review_task_class else meta[0]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "company_name", "") or "",
            source="cde_review_new",
            third_party_id=getattr(row, "accept_id", None),
            event_date=getattr(row, "center_entry_time", None),
            summary_parts=[
                event_type,
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "category", None),
                getattr(row, "acceptance_date", None),
                getattr(row, "center_entry_time", None),
                getattr(row, "review_status", None),
                getattr(row, "publicity_type", None),
                getattr(row, "review_task_class", None),
            ],
        )

    @staticmethod
    def _build_review_supplement_records(row: CDEReviewSupplement) -> List[UpsertRecord]:
        """cde_review_supplement 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_review_supplement"]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "company_name", "") or "",
            source="cde_review_supplement",
            third_party_id=getattr(row, "accept_id", None),
            event_date=getattr(row, "task_start_time", None),
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "acceptance_date", None),
                getattr(row, "task_start_time", None),
                getattr(row, "review_status", None),
                getattr(row, "publicity_type", None),
                getattr(row, "review_department", None),
                getattr(row, "review_branch", None),
                getattr(row, "type", None),
            ],
        )

    @staticmethod
    def _build_review_direct_records(row: CDEReviewDirect) -> List[UpsertRecord]:
        """cde_review_direct 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_review_direct"]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "company_name", "") or "",
            source="cde_review_direct",
            third_party_id=getattr(row, "accept_id", None),
            event_date=getattr(row, "acceptance_date", None),
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "acceptance_date", None),
                getattr(row, "publicity_type", None),
            ],
        )

    @staticmethod
    def _build_communication_records(row: CDECommunication) -> List[UpsertRecord]:
        """cde_communication 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_communication"]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "applicant_unit", "") or "",
            source="cde_communication",
            third_party_id=getattr(row, "application_number", None),
            event_date=getattr(row, "received_time", None),
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "application_number", None),
                getattr(row, "meeting_type", None),
                getattr(row, "received_time", None),
                getattr(row, "current_status", None),
            ],
        )

    @staticmethod
    def _build_priority_records(row: CDEPriority) -> List[UpsertRecord]:
        """cde_priority 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_priority"]
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        return CdeCompanyWorker._build_company_records(
            getattr(row, "registrant", "") or "",
            source="cde_priority",
            third_party_id=getattr(row, "prid_code", None),
            event_date=event_date,
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "application_date", None),
                getattr(row, "publicity_date", None),
                getattr(row, "status", None),
                getattr(row, "dosage_form", None),
                getattr(row, "specification", None),
                getattr(row, "indication", None),
                getattr(row, "is_rare_disease", None),
                getattr(row, "reason", None),
            ],
        )

    @staticmethod
    def _build_breakthrough_records(row: CDEBreakthrough) -> List[UpsertRecord]:
        """cde_breakthrough 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_breakthrough"]
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        return CdeCompanyWorker._build_company_records(
            getattr(row, "registrant", "") or "",
            source="cde_breakthrough",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=event_date,
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "bcnid_code", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "application_date", None),
                getattr(row, "publicity_date", None),
                getattr(row, "publicity_deadline", None),
                getattr(row, "is_rare_disease", None),
                getattr(row, "indication", None),
                getattr(row, "reason", None),
            ],
        )

    @staticmethod
    def _build_default_event_date_map(cde_db_path: str) -> Dict[str, str]:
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

            accept_date_map: Dict[str, str] = {}
            accept_ids_list = sorted(accept_ids)
            chunk_size = 500
            for i in range(0, len(accept_ids_list), chunk_size):
                chunk = accept_ids_list[i : i + chunk_size]
                rows = (
                    session.query(CDEAccept.accept_id, CDEAccept.acceptance_date)
                    .filter(CDEAccept.accept_id.in_(chunk))
                    .all()
                )
                for aid, date_val in rows:
                    aid_str = (aid or "").strip()
                    date_str = (date_val or "").strip()
                    if aid_str and date_str:
                        accept_date_map[aid_str] = date_str

        result: Dict[str, str] = {}
        for aid, date_str in accept_date_map.items():
            try:
                dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
                result[aid] = (dt + timedelta(days=60)).strftime("%Y-%m-%d")
            except (ValueError, IndexError):
                pass
        return result

    @staticmethod
    def _build_default_records(
        row: CDEDefault,
        default_event_date_map: Optional[Dict[str, str]] = None,
    ) -> List[UpsertRecord]:
        """cde_default 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_default"]
        accept_id = getattr(row, "accept_id", None) or ""
        date_map = default_event_date_map or {}
        event_date = date_map.get(str(accept_id).strip()) if accept_id else None
        return CdeCompanyWorker._build_company_records(
            getattr(row, "applicant_name", "") or "",
            source="cde_default",
            third_party_id=accept_id or getattr(row, "nid_code", None),
            event_date=event_date,
            summary_parts=[
                meta[0],
                meta[1],
                accept_id,
                getattr(row, "acceptid_code", None),
                getattr(row, "nid_code", None),
                getattr(row, "drug_name", None),
                getattr(row, "drug_type", None),
                getattr(row, "registration_class", None),
                getattr(row, "indication", None),
                event_date,
            ],
        )

    @staticmethod
    def _build_consultation_records(row: CDEConsultation) -> List[UpsertRecord]:
        """cde_consultation 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_consultation"]
        return CdeCompanyWorker._build_company_records(
            getattr(row, "marketing_authorization_holder", "") or "",
            source="cde_consultation",
            third_party_id=getattr(row, "id", None),
            event_date=getattr(row, "conditional_approval_date", None),
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "variety_name", None),
                getattr(row, "indication", None),
                getattr(row, "conditional_approval_date", None),
                getattr(row, "conditional_study_years", None),
                getattr(row, "certificate_validity", None),
                getattr(row, "variety_status", None),
            ],
        )

    @staticmethod
    def _build_market_drug_records(row: CDEMarketDrug) -> List[UpsertRecord]:
        """cde_market_drug 行转 upsert 记录."""
        meta = CdeCompanyWorker._SOURCE_META["cde_market_drug"]
        event_date = getattr(row, "public_notice_date", None) or getattr(row, "createddate", None)
        return CdeCompanyWorker._build_company_records(
            getattr(row, "companys", "") or "",
            source="cde_market_drug",
            third_party_id=getattr(row, "acceptid_code", None),
            event_date=event_date,
            summary_parts=[
                meta[0],
                meta[1],
                getattr(row, "accept_id", None),
                getattr(row, "acceptid_code", None),
                getattr(row, "drgnamecn", None),
                getattr(row, "drug_type", None),
                getattr(row, "registerkind", None),
                getattr(row, "public_notice_date", None),
                getattr(row, "createddate", None),
            ],
        )

    @staticmethod
    def _build_chemical_drug_records(row: CDEChemicalDrug) -> List[UpsertRecord]:
        """cde_chemical_drug 行转 upsert 记录（持有人 + 生产企业，同名合并）."""
        meta = CdeCompanyWorker._SOURCE_META["cde_chemical_drug"]
        approval_number = CdeCompanyWorker._str_or_none(getattr(row, "approval_number", None))
        if not approval_number:
            return []

        event_date = CdeCompanyWorker._str_or_none(getattr(row, "approval_date", None))
        base_summary = [
            meta[0],
            getattr(row, "drug_name", None),
            getattr(row, "active_ingredient", None),
            approval_number,
            getattr(row, "dosage_form", None),
            getattr(row, "strength", None),
            getattr(row, "marketing_status", None),
            getattr(row, "inclusion_category", None),
            getattr(row, "approval_date", None),
        ]

        holder_raw = getattr(row, "marketing_authorization_holder", "") or ""
        manufacturer_raw = getattr(row, "manufacturer", "") or ""
        holder_companies = CdeCompanyWorker._split_companies(holder_raw)
        manufacturer_companies = CdeCompanyWorker._split_companies(manufacturer_raw)
        if not holder_companies and not manufacturer_companies:
            return []

        manufacturer_set = set(manufacturer_companies)
        holder_set = set(holder_companies)
        common_names: List[str] = []
        seen_common: set[str] = set()
        for name in holder_companies:
            if name not in manufacturer_set or name in seen_common:
                continue
            seen_common.add(name)
            common_names.append(name)

        only_holder = [name for name in holder_companies if name not in manufacturer_set]
        only_manufacturer = [name for name in manufacturer_companies if name not in holder_set]

        records: List[UpsertRecord] = []
        for name in common_names:
            records.append(
                {
                    "name": name,
                    "third_party_id": approval_number,
                    "source": "cde_chemical_drug",
                    "category": classify_name(name),
                    "event_date": event_date,
                    "event_summary": CdeCompanyWorker._join_summary(
                        [*base_summary, "上市许可持有人", "生产企业"]
                    ),
                }
            )

        for name in only_holder:
            records.append(
                {
                    "name": name,
                    "third_party_id": approval_number,
                    "source": "cde_chemical_drug",
                    "category": classify_name(name),
                    "event_date": event_date,
                    "event_summary": CdeCompanyWorker._join_summary(
                        [
                            *base_summary,
                            "上市许可持有人",
                            f"生产企业:{manufacturer_raw}" if manufacturer_raw else None,
                        ]
                    ),
                }
            )

        for name in only_manufacturer:
            records.append(
                {
                    "name": name,
                    "third_party_id": approval_number,
                    "source": "cde_chemical_drug",
                    "category": classify_name(name),
                    "event_date": event_date,
                    "event_summary": CdeCompanyWorker._join_summary(
                        [
                            *base_summary,
                            "生产企业",
                            f"上市许可持有人:{holder_raw}" if holder_raw else None,
                        ]
                    ),
                }
            )
        return records

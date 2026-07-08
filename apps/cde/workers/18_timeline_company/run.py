"""企业时间线聚合 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空 cde_timeline_company 表
步骤3: 从 cde_accept 写入时间线
步骤4: 从 cde_accept_review 写入时间线
步骤5: 从 cde_communication 写入时间线
步骤6: 从 cde_priority 写入时间线
步骤7: 从 cde_breakthrough 写入时间线
步骤8: 从 cde_conditional 写入时间线
步骤9: 从 cde_default 写入时间线
步骤10: 从 cde_market_drug 写入时间线
步骤11: 从 cde_chemical_drug 写入时间线
步骤12: 汇总结果
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock
from typing import Any, ClassVar

import sqlalchemy as sa

from common.base_worker import BaseWorker
from common.company_split import split_company_names
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.models import CDETimelineCompany
from database.repositories.cde.cde_accept import CDEAcceptRepository
from database.repositories.cde.cde_accept_review import CDEAcceptReviewRepository
from database.repositories.cde.cde_breakthrough import CDEBreakthroughRepository
from database.repositories.cde.cde_chemical_drug import CDEChemicalDrugRepository
from database.repositories.cde.cde_communication import CDECommunicationRepository
from database.repositories.cde.cde_conditional import CDEConditionalRepository
from database.repositories.cde.cde_default import CDEDefaultRepository
from database.repositories.cde.cde_market_drug import CDEMarketDrugRepository
from database.repositories.cde.cde_priority import CDEPriorityRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_READ_BATCH_SIZE = 1000
_INSERT_BATCH_SIZE = 1000


@dataclass
class CompanyTimelineConfig(DatabaseConfig):
    """[company_timeline] 企业时间线聚合配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class CompanyTimelineWorker(BaseWorker):
    """企业时间线聚合 Worker：从 CDE 各业务表读取数据，统一写入 cde_timeline_company。"""

    SECTION: ClassVar[str] = "company_timeline"
    _commit_lock: ClassVar[Lock] = Lock()

    _SOURCE_META: ClassVar[dict[str, tuple]] = {
        "cde_accept": ("受理", "申请企业"),
        "cde_accept_review": ("审评进度", "申请企业"),
        "cde_communication": ("沟通交流", "申请单位"),
        "cde_priority": ("优先审评", "注册申请人"),
        "cde_breakthrough": ("突破性治疗", "注册申请人"),
        "cde_conditional": ("附条件批准", "上市许可持有人"),
        "cde_default": ("默示许可", "申请人"),
        "cde_market_drug": ("上市药品", "企业"),
        "cde_chemical_drug_holder": ("上市化学药品", "上市许可持有人"),
        "cde_chemical_drug_manufacturer": ("上市化学药品", "生产企业"),
    }

    def load_config(self) -> Any:
        """加载 company_timeline 节点配置。

        Returns:
            ``CompanyTimelineConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="企业时间线聚合")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_timeline_company.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return CompanyTimelineConfig(
            **db_cfg.__dict__,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 清空目标表 → 逐表聚合写入企业时间线 → 汇总。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "清空 cde_timeline_company 表"):
            init_db(cfg)
            with get_session_local()() as session:
                session.query(CDETimelineCompany).delete()
                with CompanyTimelineWorker._commit_lock:
                    session.commit()
            self.logger.info("  cde_timeline_company 表已清空")

        total = 0
        errors = 0

        with self.step(3, "从 cde_accept 写入时间线"):
            count, err = self._process_table(
                cfg,
                CDEAcceptRepository,
                self._process_accept,
                progress_desc="cde_accept",
            )
            total += count
            errors += err

        with self.step(4, "从 cde_accept_review 写入时间线"):
            count, err = self._process_table(cfg, CDEAcceptReviewRepository, self._process_accept_review)
            total += count
            errors += err

        with self.step(5, "从 cde_communication 写入时间线"):
            count, err = self._process_table(cfg, CDECommunicationRepository, self._process_communication)
            total += count
            errors += err

        with self.step(6, "从 cde_priority 写入时间线"):
            count, err = self._process_table(cfg, CDEPriorityRepository, self._process_priority)
            total += count
            errors += err

        with self.step(7, "从 cde_breakthrough 写入时间线"):
            count, err = self._process_table(cfg, CDEBreakthroughRepository, self._process_breakthrough)
            total += count
            errors += err

        with self.step(8, "从 cde_conditional 写入时间线"):
            count, err = self._process_table(cfg, CDEConditionalRepository, self._process_consultation)
            total += count
            errors += err

        with self.step(9, "从 cde_default 写入时间线"):
            default_event_dates = _build_default_event_date_map(cfg)
            count, err = self._process_table(
                cfg,
                CDEDefaultRepository,
                self._process_default,
                process_kwargs={"default_event_date": default_event_dates},
            )
            total += count
            errors += err

        with self.step(10, "从 cde_market_drug 写入时间线"):
            count, err = self._process_table(cfg, CDEMarketDrugRepository, self._process_market_drug)
            total += count
            errors += err

        with self.step(11, "从 cde_chemical_drug 写入时间线"):
            count, err = self._process_table(cfg, CDEChemicalDrugRepository, self._process_chemical_drug)
            total += count
            errors += err

        with self.step(12, "汇总结果", end_division=False):
            self.logger.info("  总计写入: {} 条, 失败表数: {}", total, errors)

        return self.make_result(total, total, 0, errors)

    def _process_table(
        self,
        cfg: CompanyTimelineConfig,
        repo_cls,
        process_func,
        process_kwargs: dict | None = None,
        progress_desc: str | None = None,
    ) -> tuple[int, int]:
        """分页读取源表并批量写入 cde_timeline_company。

        按 ``_READ_BATCH_SIZE`` 分页读取源表，每页按企业名拆分转换为目标记录后，
        再按 ``_INSERT_BATCH_SIZE`` 分片插入并提交，避免大事务和内存堆积。

        Args:
            cfg: worker 配置。
            repo_cls: 源表 Repository 类。
            process_func: 将源表行转换为目标记录列表的函数。
            process_kwargs: 传给 process_func 的额外关键字参数。
            progress_desc: 非空时在终端展示读取进度条描述。

        Returns:
            ``(写入条数, 失败标记)``；失败标记为 0 表示成功，1 表示异常。
        """
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = repo_cls(session)
                total_rows = repo.count_all()
                total_written = 0
                kwargs = process_kwargs or {}
                pbar = (
                    create_tqdm(
                        total=total_rows,
                        desc=progress_desc,
                        unit="条",
                        leave=False,
                    )
                    if progress_desc and total_rows > 0
                    else None
                )
                try:
                    for offset in range(0, total_rows, _READ_BATCH_SIZE):
                        # 分页读取源表，避免企业拆分后目标记录在内存中持续累积
                        rows = repo.list_all(offset=offset, limit=_READ_BATCH_SIZE)
                        batch_records: list = []
                        for row in rows:
                            records = process_func(row, **kwargs)
                            if records:
                                batch_records.extend(records)

                        for start in range(0, len(batch_records), _INSERT_BATCH_SIZE):
                            # 分片插入并及时提交，减少大事务对 SQLite 写锁的占用
                            insert_batch = batch_records[start : start + _INSERT_BATCH_SIZE]
                            session.execute(sa.insert(CDETimelineCompany), insert_batch)
                            with CompanyTimelineWorker._commit_lock:
                                session.commit()
                            total_written += len(insert_batch)

                        if pbar is not None:
                            pbar.update(len(rows))
                finally:
                    if pbar is not None:
                        pbar.close()

                self.logger.info("  写入 {} 条", total_written)
                return total_written, 0
        except Exception as exc:
            self.logger.exception("  写入失败 - {}", exc)
            return 0, 1

    @staticmethod
    def _process_accept(row) -> list:
        raw = getattr(row, "company_name", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_accept"]
        companies = split_company_names(raw)
        return [
            {
                "company_name": c,
                "raw_company_name": raw,
                "company_role": meta[1],
                "event_type": meta[0],
                "event_date": getattr(row, "acceptance_date", None),
                "drug_name": getattr(row, "drug_name", None),
                "accept_id": getattr(row, "accept_id", None),
                "source_table": "cde_accept",
                "source_id": getattr(row, "acceptid_code", None),
            }
            for c in companies
        ]

    @staticmethod
    def _process_accept_review(row) -> list:
        raw = getattr(row, "company_name", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_accept_review"]
        companies = split_company_names(raw)
        return [
            {
                "company_name": c,
                "raw_company_name": raw,
                "company_role": meta[1],
                "event_type": meta[0],
                "event_date": getattr(row, "acceptance_date", None),
                "drug_name": getattr(row, "drug_name", None),
                "accept_id": getattr(row, "accept_id", None),
                "source_table": "cde_accept_review",
                "source_id": getattr(row, "acceptid_code", None),
            }
            for c in companies
        ]

    @staticmethod
    def _process_communication(row) -> list:
        raw = getattr(row, "applicant_unit", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_communication"]
        companies = split_company_names(raw)
        return [
            {
                "company_name": c,
                "raw_company_name": raw,
                "company_role": meta[1],
                "event_type": meta[0],
                "event_date": getattr(row, "received_time", None),
                "drug_name": None,
                "accept_id": None,
                "source_table": "cde_communication",
                "source_id": getattr(row, "application_number", None),
            }
            for c in companies
        ]

    @staticmethod
    def _process_priority(row) -> list:
        raw = getattr(row, "registrant", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_priority"]
        companies = split_company_names(raw)
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": meta[1],
                    "event_type": meta[0],
                    "event_date": event_date,
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_priority",
                    "source_id": getattr(row, "prid_code", None),
                }
            )
        return records

    @staticmethod
    def _process_breakthrough(row) -> list:
        raw = getattr(row, "registrant", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_breakthrough"]
        companies = split_company_names(raw)
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": meta[1],
                    "event_type": meta[0],
                    "event_date": event_date,
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_breakthrough",
                    "source_id": getattr(row, "acceptid_code", None),
                }
            )
        return records

    @staticmethod
    def _process_consultation(row) -> list:
        raw = getattr(row, "marketing_authorization_holder", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_conditional"]
        companies = split_company_names(raw)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": meta[1],
                    "event_type": meta[0],
                    "event_date": getattr(row, "conditional_approval_date", None),
                    "drug_name": getattr(row, "variety_name", None),
                    "accept_id": None,
                    "source_table": "cde_conditional",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_default(row, default_event_date: dict[str, str] | None = None) -> list:
        raw = getattr(row, "applicant_name", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_default"]
        companies = split_company_names(raw)
        accept_id = getattr(row, "accept_id", None) or ""
        date_map = default_event_date or {}
        event_date = date_map.get(accept_id) or None
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": meta[1],
                    "event_type": meta[0],
                    "event_date": event_date,
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": accept_id or None,
                    "source_table": "cde_default",
                    "source_id": accept_id or None,
                }
            )
        return records

    @staticmethod
    def _process_market_drug(row) -> list:
        raw = getattr(row, "companys", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_market_drug"]
        companies = split_company_names(raw)
        event_date = getattr(row, "public_notice_date", None) or getattr(row, "createddate", None)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": meta[1],
                    "event_type": meta[0],
                    "event_date": event_date,
                    "drug_name": getattr(row, "drgnamecn", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_market_drug",
                    "source_id": getattr(row, "acceptid_code", None),
                }
            )
        return records

    @staticmethod
    def _process_chemical_drug(row) -> list:
        records = []

        meta_holder = CompanyTimelineWorker._SOURCE_META["cde_chemical_drug_holder"]
        holder_raw = getattr(row, "marketing_authorization_holder", "") or ""
        holder_companies = split_company_names(holder_raw)
        for c in holder_companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": holder_raw,
                    "company_role": meta_holder[1],
                    "event_type": meta_holder[0],
                    "event_date": getattr(row, "approval_date", None),
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": None,
                    "source_table": "cde_chemical_drug",
                    "source_id": getattr(row, "approval_number", None),
                }
            )

        meta_manufacturer = CompanyTimelineWorker._SOURCE_META["cde_chemical_drug_manufacturer"]
        manufacturer_raw = getattr(row, "manufacturer", "") or ""
        manufacturer_companies = split_company_names(manufacturer_raw)
        for c in manufacturer_companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": manufacturer_raw,
                    "company_role": meta_manufacturer[1],
                    "event_type": meta_manufacturer[0],
                    "event_date": getattr(row, "approval_date", None),
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": None,
                    "source_table": "cde_chemical_drug",
                    "source_id": getattr(row, "approval_number", None),
                }
            )

        return records


def _build_default_event_date_map(cfg) -> dict[str, str]:
    """查询 cde_accept 表，为每个 accept_id 计算 acceptance_date + 60 天."""
    init_db(cfg)
    with get_session_local()() as session:
        default_repo = CDEDefaultRepository(session)
        total_rows = default_repo.count_all()
        accept_ids: set[str] = set()
        for offset in range(0, total_rows, _READ_BATCH_SIZE):
            # 只提取 cde_default 涉及的 accept_id，避免全量扫描 cde_accept
            default_rows = default_repo.list_all(offset=offset, limit=_READ_BATCH_SIZE)
            accept_ids.update((getattr(r, "accept_id", "") or "").strip() for r in default_rows)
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
    CompanyTimelineWorker.main()

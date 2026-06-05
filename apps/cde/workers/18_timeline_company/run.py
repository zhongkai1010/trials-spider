"""企业时间线聚合 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空 cde_timeline_company 表
步骤3: 从 cde_accept 写入时间线
步骤4: 从 cde_accept_review 写入时间线
步骤5: 从 cde_communication 写入时间线
步骤6: 从 cde_priority 写入时间线
步骤7: 从 cde_breakthrough 写入时间线
步骤8: 从 cde_consultation 写入时间线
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
from database import get_session_local, init_db
from database.models import CDETimelineCompany
from database.repositories.cde_accept import CDEAcceptRepository
from database.repositories.cde_accept_review import CDEAcceptReviewRepository
from database.repositories.cde_breakthrough import CDEBreakthroughRepository
from database.repositories.cde_chemical_drug import CDEChemicalDrugRepository
from database.repositories.cde_communication import CDECommunicationRepository
from database.repositories.cde_consultation import CDEConsultationRepository
from database.repositories.cde_default import CDEDefaultRepository
from database.repositories.cde_market_drug import CDEMarketDrugRepository
from database.repositories.cde_priority import CDEPriorityRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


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
        "cde_consultation": ("附条件批准", "上市许可持有人"),
        "cde_default": ("默示许可", "申请人"),
        "cde_market_drug": ("上市药品", "企业"),
        "cde_chemical_drug_holder": ("上市化学药品", "上市许可持有人"),
        "cde_chemical_drug_manufacturer": ("上市化学药品", "生产企业"),
    }

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "company_timeline"
        name = self.config.get(sec, "name", fallback="企业时间线聚合")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_timeline_company.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return CompanyTimelineConfig(
            **db_cfg.__dict__,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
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
            count, err = self._process_table(cfg, CDEAcceptRepository, self._process_accept)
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

        with self.step(8, "从 cde_consultation 写入时间线"):
            count, err = self._process_table(cfg, CDEConsultationRepository, self._process_consultation)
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
    ) -> tuple:
        try:
            init_db(cfg)
            with get_session_local()() as session:
                repo = repo_cls(session)
                rows = repo.list_by(limit=-1)
                all_records: list = []
                kwargs = process_kwargs or {}
                for row in rows:
                    records = process_func(row, **kwargs)
                    if records:
                        all_records.extend(records)
                if all_records:
                    session.execute(sa.insert(CDETimelineCompany), all_records)
                    with CompanyTimelineWorker._commit_lock:
                        session.commit()
                count = len(all_records)
                self.logger.info("  写入 {} 条", count)
                return count, 0
        except Exception as exc:
            self.logger.exception("  写入失败 - {}", exc)
            return 0, 1

    @staticmethod
    def _split_companies(raw: str) -> list[str]:
        """按 ``;`` 拆分企业名称，过滤无效值。

        清洗规则：
        1. 去除首尾空白
        2. 去除首尾单引号和斜杠
        3. 过滤掉 ``-`` 纯占位符
        4. 过滤掉包含 2 个及以上 ``-`` 的无效值（如 ``----``、
           ``---`` 等占位串），防止脏数据写入
        5. 去重，保留首次出现顺序
        """
        if not raw:
            return []
        parts = raw.split(";")
        seen: set[str] = set()
        result = []
        for p in parts:
            p = p.strip().strip("'").strip("/").strip()
            if not p or p in ("-", "无") or p.upper() == "N/A":
                continue
            if p.count("-") >= 2:
                continue
            if p in seen:
                continue
            seen.add(p)
            result.append(p)
        return result

    @staticmethod
    def _process_accept(row) -> list:
        raw = getattr(row, "company_name", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_accept"]
        companies = CompanyTimelineWorker._split_companies(raw)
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
        companies = CompanyTimelineWorker._split_companies(raw)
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
        companies = CompanyTimelineWorker._split_companies(raw)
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
        companies = CompanyTimelineWorker._split_companies(raw)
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
        companies = CompanyTimelineWorker._split_companies(raw)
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
        meta = CompanyTimelineWorker._SOURCE_META["cde_consultation"]
        companies = CompanyTimelineWorker._split_companies(raw)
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
                    "source_table": "cde_consultation",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_default(row, default_event_date: dict[str, str] | None = None) -> list:
        raw = getattr(row, "applicant_name", "") or ""
        meta = CompanyTimelineWorker._SOURCE_META["cde_default"]
        companies = CompanyTimelineWorker._split_companies(raw)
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
        companies = CompanyTimelineWorker._split_companies(raw)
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
        holder_companies = CompanyTimelineWorker._split_companies(holder_raw)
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
        manufacturer_companies = CompanyTimelineWorker._split_companies(manufacturer_raw)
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
        default_rows = default_repo.list_by(limit=-1)
        accept_ids = {getattr(r, "accept_id", "") or "" for r in default_rows}
        accept_ids = {aid for aid in accept_ids if aid}
        if not accept_ids:
            return {}

        accept_repo = CDEAcceptRepository(session)
        accept_rows = accept_repo.list_by(limit=-1)
        accept_date_map: dict[str, str] = {}
        for row in accept_rows:
            aid = (getattr(row, "accept_id", "") or "").strip()
            date_val = (getattr(row, "acceptance_date", "") or "").strip()
            if aid and date_val and aid in accept_ids:
                accept_date_map[aid] = date_val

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

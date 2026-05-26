"""企业时间线聚合 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空 cde_company_timeline 表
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
from typing import Any, ClassVar, Dict, List

import sqlalchemy as sa

from common.base_worker import BaseWorker
from common.config import DatabaseConfig, load_database_config
from databse.base import get_session_local, init_db
from databse.models.cde import CDECompanyTimeline
from databse.repositories.cde_accept import CDEAcceptRepository
from databse.repositories.cde_accept_review import CDEAcceptReviewRepository
from databse.repositories.cde_breakthrough import CDEBreakthroughRepository
from databse.repositories.cde_chemical_drug import CDEChemicalDrugRepository
from databse.repositories.cde_communication import CDECommunicationRepository
from databse.repositories.cde_consultation import CDEConsultationRepository
from databse.repositories.cde_default import CDEDefaultRepository
from databse.repositories.cde_market_drug import CDEMarketDrugRepository
from databse.repositories.cde_priority import CDEPriorityRepository


@dataclass
class CompanyTimelineConfig(DatabaseConfig):
    """[company_timeline] 企业时间线聚合配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class CompanyTimelineWorker(BaseWorker):
    """企业时间线聚合 Worker：从 CDE 各业务表读取数据，统一写入 cde_company_timeline。"""

    SECTION: ClassVar[str] = "company_timeline"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "company_timeline"
        name = self.config.get(sec, "name", fallback="企业时间线聚合")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_company_timeline.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return CompanyTimelineConfig(
            **db_cfg.__dict__,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "清空 cde_company_timeline 表"):
            init_db(db_path=database_path)
            with get_session_local()() as session:
                session.query(CDECompanyTimeline).delete()
                session.commit()
            self.logger.info("  cde_company_timeline 表已清空")

        total = 0
        errors = 0

        with self.step(3, "从 cde_accept 写入时间线"):
            count, err = self._process_table(database_path, CDEAcceptRepository, self._process_accept)
            total += count
            errors += err

        with self.step(4, "从 cde_accept_review 写入时间线"):
            count, err = self._process_table(database_path, CDEAcceptReviewRepository, self._process_accept_review)
            total += count
            errors += err

        with self.step(5, "从 cde_communication 写入时间线"):
            count, err = self._process_table(database_path, CDECommunicationRepository, self._process_communication)
            total += count
            errors += err

        with self.step(6, "从 cde_priority 写入时间线"):
            count, err = self._process_table(database_path, CDEPriorityRepository, self._process_priority)
            total += count
            errors += err

        with self.step(7, "从 cde_breakthrough 写入时间线"):
            count, err = self._process_table(database_path, CDEBreakthroughRepository, self._process_breakthrough)
            total += count
            errors += err

        with self.step(8, "从 cde_consultation 写入时间线"):
            count, err = self._process_table(database_path, CDEConsultationRepository, self._process_consultation)
            total += count
            errors += err

        with self.step(9, "从 cde_default 写入时间线"):
            count, err = self._process_table(database_path, CDEDefaultRepository, self._process_default)
            total += count
            errors += err

        with self.step(10, "从 cde_market_drug 写入时间线"):
            count, err = self._process_table(database_path, CDEMarketDrugRepository, self._process_market_drug)
            total += count
            errors += err

        with self.step(11, "从 cde_chemical_drug 写入时间线"):
            count, err = self._process_table(database_path, CDEChemicalDrugRepository, self._process_chemical_drug)
            total += count
            errors += err

        with self.step(12, "汇总结果", end_division=False):
            self.logger.info("  总计写入: %d 条, 失败表数: %d", total, errors)

        return self.make_result(total, total, 0, errors)

    def _process_table(
        self,
        database_path: str,
        repo_cls,
        process_func,
    ) -> tuple:
        try:
            init_db(db_path=database_path)
            with get_session_local()() as session:
                repo = repo_cls(session)
                rows = repo.list_by(limit=-1)
                all_records: list = []
                for row in rows:
                    records = process_func(row)
                    if records:
                        all_records.extend(records)
                if all_records:
                    session.execute(sa.insert(CDECompanyTimeline), all_records)
                    session.commit()
                count = len(all_records)
                self.logger.info("  写入 %d 条", count)
                return count, 0
        except Exception as exc:
            self.logger.error("  写入失败 - %s", exc, exc_info=True)
            return 0, 1

    @staticmethod
    def _split_companies(raw: str) -> List[str]:
        if not raw:
            return []
        parts = raw.split(";")
        result = []
        for p in parts:
            p = p.strip().strip("'").strip("/").strip()
            if p and p != "-":
                result.append(p)
        return result

    @staticmethod
    def _process_accept(row) -> list:
        raw = getattr(row, "company_name", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        return [
            {
                "company_name": c,
                "raw_company_name": raw,
                "company_role": "申请企业",
                "event_type": "受理",
                "event_date": getattr(row, "acceptance_date", None),
                "drug_name": getattr(row, "drug_name", None),
                "accept_id": getattr(row, "accept_id", None),
                "source_table": "cde_accept",
                "source_id": getattr(row, "id", None),
            }
            for c in companies
        ]

    @staticmethod
    def _process_accept_review(row) -> list:
        raw = getattr(row, "company_name", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        return [
            {
                "company_name": c,
                "raw_company_name": raw,
                "company_role": "申请企业",
                "event_type": "审评进度",
                "event_date": getattr(row, "acceptance_date", None),
                "drug_name": getattr(row, "drug_name", None),
                "accept_id": getattr(row, "accept_id", None),
                "source_table": "cde_accept_review",
                "source_id": getattr(row, "id", None),
            }
            for c in companies
        ]

    @staticmethod
    def _process_communication(row) -> list:
        raw = getattr(row, "applicant_unit", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        return [
            {
                "company_name": c,
                "raw_company_name": raw,
                "company_role": "申请单位",
                "event_type": "沟通交流",
                "event_date": getattr(row, "received_time", None),
                "drug_name": None,
                "accept_id": None,
                "source_table": "cde_communication",
                "source_id": getattr(row, "id", None),
            }
            for c in companies
        ]

    @staticmethod
    def _process_priority(row) -> list:
        raw = getattr(row, "registrant", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": "注册申请人",
                    "event_type": "优先审评",
                    "event_date": event_date,
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_priority",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_breakthrough(row) -> list:
        raw = getattr(row, "registrant", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        event_date = getattr(row, "publicity_date", None) or getattr(row, "application_date", None)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": "注册申请人",
                    "event_type": "突破性治疗",
                    "event_date": event_date,
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_breakthrough",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_consultation(row) -> list:
        raw = getattr(row, "marketing_authorization_holder", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": "上市许可持有人",
                    "event_type": "附条件批准",
                    "event_date": getattr(row, "conditional_approval_date", None),
                    "drug_name": getattr(row, "variety_name", None),
                    "accept_id": None,
                    "source_table": "cde_consultation",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_default(row) -> list:
        raw = getattr(row, "applicant_name", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": "申请人",
                    "event_type": "默示许可",
                    "event_date": None,
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_default",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_market_drug(row) -> list:
        raw = getattr(row, "companys", "") or ""
        companies = CompanyTimelineWorker._split_companies(raw)
        event_date = getattr(row, "public_notice_date", None) or getattr(row, "createddate", None)
        records = []
        for c in companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": raw,
                    "company_role": "企业",
                    "event_type": "上市药品",
                    "event_date": event_date,
                    "drug_name": getattr(row, "drgnamecn", None),
                    "accept_id": getattr(row, "accept_id", None),
                    "source_table": "cde_market_drug",
                    "source_id": getattr(row, "id", None),
                }
            )
        return records

    @staticmethod
    def _process_chemical_drug(row) -> list:
        records = []

        holder_raw = getattr(row, "marketing_authorization_holder", "") or ""
        holder_companies = CompanyTimelineWorker._split_companies(holder_raw)
        for c in holder_companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": holder_raw,
                    "company_role": "上市许可持有人",
                    "event_type": "上市化学药品",
                    "event_date": getattr(row, "approval_date", None),
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": None,
                    "source_table": "cde_chemical_drug",
                    "source_id": getattr(row, "id", None),
                }
            )

        manufacturer_raw = getattr(row, "manufacturer", "") or ""
        manufacturer_companies = CompanyTimelineWorker._split_companies(manufacturer_raw)
        for c in manufacturer_companies:
            records.append(
                {
                    "company_name": c,
                    "raw_company_name": manufacturer_raw,
                    "company_role": "生产企业",
                    "event_type": "上市化学药品",
                    "event_date": getattr(row, "approval_date", None),
                    "drug_name": getattr(row, "drug_name", None),
                    "accept_id": None,
                    "source_table": "cde_chemical_drug",
                    "source_id": getattr(row, "id", None),
                }
            )

        return records

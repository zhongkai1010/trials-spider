"""受理号时间线聚合 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空 cde_accept_timeline 表
步骤3: 从 cde_accept 写入时间线
步骤4: 从 cde_accept_review 写入时间线
步骤5: 从 cde_review_new 写入时间线
步骤6: 从 cde_review_supplement 写入时间线
步骤7: 从 cde_review_direct 写入时间线
步骤8: 从 cde_communication 写入时间线
步骤9: 从 cde_priority 写入时间线
步骤10: 从 cde_breakthrough 写入时间线
步骤11: 从 cde_consultation 写入时间线
步骤12: 从 cde_default 写入时间线
步骤13: 从 cde_market_drug 写入时间线
步骤14: 汇总结果
"""

from dataclasses import dataclass
from typing import Any, ClassVar, Dict

import sqlalchemy as sa

from common.base_worker import BaseWorker
from common.config import DatabaseConfig, load_database_config
from databse.base import get_session_local, init_db
from databse.models.cde import CDEAcceptTimeline
from databse.repositories.cde_accept import CDEAcceptRepository
from databse.repositories.cde_accept_review import CDEAcceptReviewRepository
from databse.repositories.cde_breakthrough import CDEBreakthroughRepository
from databse.repositories.cde_communication import CDECommunicationRepository
from databse.repositories.cde_consultation import CDEConsultationRepository
from databse.repositories.cde_default import CDEDefaultRepository
from databse.repositories.cde_market_drug import CDEMarketDrugRepository
from databse.repositories.cde_priority import CDEPriorityRepository
from databse.repositories.cde_review_direct import CDEReviewDirectRepository
from databse.repositories.cde_review_new import CDEReviewNewRepository
from databse.repositories.cde_review_supplement import CDEReviewSupplementRepository


@dataclass
class AcceptTimelineConfig(DatabaseConfig):
    """[accept_timeline] 受理号时间线聚合配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class AcceptTimelineWorker(BaseWorker):
    """受理号时间线聚合 Worker：从 CDE 各业务表读取数据，统一写入 cde_accept_timeline。"""

    SECTION: ClassVar[str] = "accept_timeline"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "accept_timeline"
        name = self.config.get(sec, "name", fallback="受理号时间线聚合")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_accept_timeline.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return AcceptTimelineConfig(
            **db_cfg.__dict__,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "清空 cde_accept_timeline 表"):
            init_db(db_path=database_path)
            with get_session_local()() as session:
                session.query(CDEAcceptTimeline).delete()
                session.commit()
            self.logger.info("  cde_accept_timeline 表已清空")

        total = 0
        errors = 0

        # --------------- 步骤 3: cde_accept ---------------
        with self.step(3, "从 cde_accept 写入时间线"):
            count, err = self._process_table(database_path, CDEAcceptRepository, self._process_accept)
            total += count
            errors += err

        # --------------- 步骤 4: cde_accept_review ---------------
        with self.step(4, "从 cde_accept_review 写入时间线"):
            count, err = self._process_table(database_path, CDEAcceptReviewRepository, self._process_accept_review)
            total += count
            errors += err

        # --------------- 步骤 5: cde_review_new ---------------
        with self.step(5, "从 cde_review_new 写入时间线"):
            count, err = self._process_table(database_path, CDEReviewNewRepository, self._process_review_new)
            total += count
            errors += err

        # --------------- 步骤 6: cde_review_supplement ---------------
        with self.step(6, "从 cde_review_supplement 写入时间线"):
            count, err = self._process_table(
                database_path, CDEReviewSupplementRepository, self._process_review_supplement
            )
            total += count
            errors += err

        # --------------- 步骤 7: cde_review_direct ---------------
        with self.step(7, "从 cde_review_direct 写入时间线"):
            count, err = self._process_table(database_path, CDEReviewDirectRepository, self._process_review_direct)
            total += count
            errors += err

        # --------------- 步骤 8: cde_communication ---------------
        with self.step(8, "从 cde_communication 写入时间线"):
            count, err = self._process_table(database_path, CDECommunicationRepository, self._process_communication)
            total += count
            errors += err

        # --------------- 步骤 9: cde_priority ---------------
        with self.step(9, "从 cde_priority 写入时间线"):
            count, err = self._process_table(database_path, CDEPriorityRepository, self._process_priority)
            total += count
            errors += err

        # --------------- 步骤 10: cde_breakthrough ---------------
        with self.step(10, "从 cde_breakthrough 写入时间线"):
            count, err = self._process_table(database_path, CDEBreakthroughRepository, self._process_breakthrough)
            total += count
            errors += err

        # --------------- 步骤 11: cde_consultation ---------------
        with self.step(11, "从 cde_consultation 写入时间线"):
            count, err = self._process_table(database_path, CDEConsultationRepository, self._process_consultation)
            total += count
            errors += err

        # --------------- 步骤 12: cde_default ---------------
        with self.step(12, "从 cde_default 写入时间线"):
            count, err = self._process_table(database_path, CDEDefaultRepository, self._process_default)
            total += count
            errors += err

        # --------------- 步骤 13: cde_market_drug ---------------
        with self.step(13, "从 cde_market_drug 写入时间线"):
            count, err = self._process_table(database_path, CDEMarketDrugRepository, self._process_market_drug)
            total += count
            errors += err

        # --------------- 步骤 14: 汇总结果 ---------------
        with self.step(14, "汇总结果", end_division=False):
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
                    session.execute(sa.insert(CDEAcceptTimeline), all_records)
                    session.commit()
                count = len(all_records)
                self.logger.info("  写入 %d 条", count)
                return count, 0
        except Exception as exc:
            self.logger.error("  写入失败 - %s", exc, exc_info=True)
            return 0, 1

    @staticmethod
    def _process_accept(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": "受理",
                "event_date": getattr(row, "acceptance_date", None),
                "event_status": getattr(row, "application_type", None),
                "source_table": "cde_accept",
                "remark": getattr(row, "registration_class", None),
            }
        ]

    @staticmethod
    def _process_accept_review(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": getattr(row, "company_name", None),
                "event_type": "审评进度",
                "event_date": getattr(row, "acceptance_date", None),
                "event_status": getattr(row, "application_type", None),
                "source_table": "cde_accept_review",
                "remark": getattr(row, "registration_class", None),
            }
        ]

    @staticmethod
    def _process_review_new(row) -> list:
        rtc = getattr(row, "review_task_class", "") or ""
        event_type = f"新报公示-{rtc}" if rtc else "新报公示"
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": None,
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": None,
                "event_type": event_type,
                "event_date": getattr(row, "center_entry_time", None),
                "event_status": getattr(row, "review_status", None),
                "source_table": "cde_review_new",
                "remark": getattr(row, "publicity_type", None),
            }
        ]

    @staticmethod
    def _process_review_supplement(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": None,
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": None,
                "event_type": "补充申请",
                "event_date": getattr(row, "task_start_time", None),
                "event_status": getattr(row, "review_status", None),
                "source_table": "cde_review_supplement",
                "remark": getattr(row, "publicity_type", None),
            }
        ]

    @staticmethod
    def _process_review_direct(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": None,
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": getattr(row, "drug_type", None),
                "company_name": None,
                "event_type": "直接审批",
                "event_date": getattr(row, "acceptance_date", None),
                "event_status": getattr(row, "publicity_type", None),
                "source_table": "cde_review_direct",
                "remark": None,
            }
        ]

    @staticmethod
    def _process_communication(row) -> list:
        return [
            {
                "accept_id": getattr(row, "application_number", None),
                "acceptid_code": None,
                "drug_name": None,
                "drug_type": None,
                "company_name": getattr(row, "applicant_unit", None),
                "event_type": "沟通交流",
                "event_date": getattr(row, "received_time", None),
                "event_status": getattr(row, "current_status", None),
                "source_table": "cde_communication",
                "remark": getattr(row, "meeting_type", None),
            }
        ]

    @staticmethod
    def _process_priority(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": getattr(row, "registrant", None),
                "event_type": "优先审评-申请",
                "event_date": getattr(row, "application_date", None),
                "event_status": getattr(row, "status", None),
                "source_table": "cde_priority",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": getattr(row, "registrant", None),
                "event_type": "优先审评-公示",
                "event_date": getattr(row, "publicity_date", None),
                "event_status": getattr(row, "status", None),
                "source_table": "cde_priority",
                "remark": getattr(row, "indication", None),
            },
        ]

    @staticmethod
    def _process_breakthrough(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": getattr(row, "registrant", None),
                "event_type": "突破性治疗-申请",
                "event_date": getattr(row, "application_date", None),
                "event_status": None,
                "source_table": "cde_breakthrough",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": getattr(row, "registrant", None),
                "event_type": "突破性治疗-公示",
                "event_date": getattr(row, "publicity_date", None),
                "event_status": None,
                "source_table": "cde_breakthrough",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": getattr(row, "registrant", None),
                "event_type": "突破性治疗-公示截止",
                "event_date": getattr(row, "publicity_deadline", None),
                "event_status": None,
                "source_table": "cde_breakthrough",
                "remark": getattr(row, "indication", None),
            },
        ]

    @staticmethod
    def _process_consultation(row) -> list:
        return [
            {
                "accept_id": None,
                "acceptid_code": None,
                "drug_name": getattr(row, "variety_name", None),
                "drug_type": None,
                "company_name": getattr(row, "marketing_authorization_holder", None),
                "event_type": "附条件批准-批准",
                "event_date": getattr(row, "conditional_approval_date", None),
                "event_status": getattr(row, "variety_status", None),
                "source_table": "cde_consultation",
                "remark": getattr(row, "indication", None),
            },
            {
                "accept_id": None,
                "acceptid_code": None,
                "drug_name": getattr(row, "variety_name", None),
                "drug_type": None,
                "company_name": getattr(row, "marketing_authorization_holder", None),
                "event_type": "附条件批准-有效期",
                "event_date": getattr(row, "certificate_validity", None),
                "event_status": getattr(row, "variety_status", None),
                "source_table": "cde_consultation",
                "remark": getattr(row, "indication", None),
            },
        ]

    @staticmethod
    def _process_default(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": None,
                "drug_name": getattr(row, "drug_name", None),
                "drug_type": None,
                "company_name": getattr(row, "applicant_name", None),
                "event_type": "默示许可",
                "event_date": None,
                "event_status": getattr(row, "registration_class", None),
                "source_table": "cde_default",
                "remark": getattr(row, "indication", None),
            }
        ]

    @staticmethod
    def _process_market_drug(row) -> list:
        return [
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drgnamecn", None),
                "drug_type": getattr(row, "drugtype", None),
                "company_name": getattr(row, "companys", None),
                "event_type": "上市药品-承办",
                "event_date": getattr(row, "createddate", None),
                "event_status": getattr(row, "registerkind", None),
                "source_table": "cde_market_drug",
                "remark": None,
            },
            {
                "accept_id": getattr(row, "accept_id", None),
                "acceptid_code": getattr(row, "acceptid_code", None),
                "drug_name": getattr(row, "drgnamecn", None),
                "drug_type": getattr(row, "drugtype", None),
                "company_name": getattr(row, "companys", None),
                "event_type": "上市药品-公示",
                "event_date": getattr(row, "public_notice_date", None),
                "event_status": getattr(row, "registerkind", None),
                "source_table": "cde_market_drug",
                "remark": None,
            },
        ]

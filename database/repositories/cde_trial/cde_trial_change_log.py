"""cde_trial_change_log -- Repository

变更日志按 (registration_number, source_date, compare_date) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_change_log.py``

"""

from collections.abc import Iterable
from typing import Any

from database.models import CDETrialChangeLog
from database.repositories.base import BaseRepository

# 变更日志所有字段顺序(与表结构保持一致)
_CHANGE_LOG_FIELDS: list[str] = [
    "registration_number",
    "source_date",
    "compare_date",
    "related_registration_number_old",
    "related_registration_number_new",
    "former_name_old",
    "former_name_new",
    "popular_title_old",
    "popular_title_new",
    "trial_protocol_dup_reason_old",
    "trial_protocol_dup_reason_new",
    "latest_protocol_version_old",
    "latest_protocol_version_new",
    "version_date_old",
    "version_date_new",
    "contact_name_old",
    "contact_name_new",
    "contact_landline_old",
    "contact_landline_new",
    "contact_mobile_old",
    "contact_mobile_new",
    "contact_email_old",
    "contact_email_new",
    "contact_address_old",
    "contact_address_new",
    "contact_zip_code_old",
    "contact_zip_code_new",
    "funding_source_old",
    "funding_source_new",
    "inclusion_criteria_old",
    "inclusion_criteria_new",
    "exclusion_criteria_old",
    "exclusion_criteria_new",
    "insurance_for_subjects_old",
    "insurance_for_subjects_new",
    "principal_investigator_info_old",
    "principal_investigator_info_new",
    "participating_institutions_info_old",
    "participating_institutions_info_new",
    "trial_status_old",
    "trial_status_new",
    "current_enrollment_domestic_old",
    "current_enrollment_domestic_new",
    "current_enrollment_foreign_old",
    "current_enrollment_foreign_new",
]


class CDETrialChangeLogRepository(BaseRepository[CDETrialChangeLog]):
    model = CDETrialChangeLog

    def exists_by_keys(self, reg: str, source_date: str, compare_date: str) -> bool:
        """按三个键判断变更日志是否存在。"""
        return self.exists(registration_number=reg, source_date=source_date, compare_date=compare_date)

    def upsert_by_row(self, row: dict[str, Any]) -> CDETrialChangeLog:
        """按 ``(registration_number, source_date, compare_date)`` 插入或更新单条记录."""
        reg = (row.get("registration_number") or "").strip()
        sd = row.get("source_date", "")
        cd = row.get("compare_date", "")
        if not reg or not sd or not cd:
            raise ValueError("registration_number, source_date, compare_date are required")
        existing = self.get_or_none(registration_number=reg, source_date=sd, compare_date=cd)

        if existing:
            for k, v in row.items():
                if hasattr(existing, k):
                    setattr(existing, k, v)

            self._finalize(commit=True)

            return existing
        instance = self.model(**row)

        self.session.add(instance)

        self._finalize(commit=True)

        return instance

    def upsert_batch(self, rows: Iterable[dict[str, Any]]) -> None:
        """批量 upsert 变更日志.

        Args:
            rows: 变更日志字典的可迭代对象
        """
        has_row = False
        for row in rows:
            reg = (row.get("registration_number") or "").strip()
            sd = row.get("source_date", "")
            cd = row.get("compare_date", "")
            if not reg or not sd or not cd:
                continue
            existing = self.get_or_none(registration_number=reg, source_date=sd, compare_date=cd)
            if existing:
                for k, v in row.items():
                    if hasattr(existing, k):
                        setattr(existing, k, v)
            else:
                self.session.add(self.model(**row))
            has_row = True
        if has_row:
            self._finalize(commit=True)

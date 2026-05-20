"""cde_trials_change_logs -- Repository"""

from __future__ import annotations

from typing import Any, Dict

from databse.models import CDETrialChangeLog
from databse.repositories.base import BaseRepository


class CDETrialsChangeLogsRepository(BaseRepository[CDETrialChangeLog]):
    model = CDETrialChangeLog

    def exists_by_keys(self, reg: str, source_date: str, compare_date: str) -> bool:
        return self.exists(registration_number=reg, source_date=source_date, compare_date=compare_date)

    def upsert_by_row(self, row: Dict[str, Any]) -> CDETrialChangeLog:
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
            self.session.commit()
            return existing
        instance = self.model(**row)
        self.session.add(instance)
        self.session.commit()
        return instance

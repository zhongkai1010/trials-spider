"""cde_trials_ethics -- Repository

伦理委员会审查明细按 (registration_number, name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trials_ethics.py``

"""
from typing import List, Optional

from databse.models import CDETrialEthic
from databse.repositories.base import BaseRepository


class CDETrialsEthicsRepository(BaseRepository[CDETrialEthic]):
    model = CDETrialEthic

    def list_by_registration_number(self, reg: str) -> List[CDETrialEthic]:

        return self.list_by(registration_number=reg, limit=-1)

    def upsert(
        self,

        registration_number: str,
        name: str,
        review_conclusion: Optional[str] = None,
        approval_date: Optional[str] = None,
        *,
        commit: bool = True,
    ) -> None:
        rn = (registration_number or "").strip()
        nm = (name or "").strip()
        if not rn or not nm:
            return

        def _s(v: Optional[str]) -> str:
            return (v if v is not None else "").strip()

        data = dict(
            registration_number=rn,
            name=nm,
            review_conclusion=_s(review_conclusion) or None,
            approval_date=_s(approval_date) or None,
        )
        self.batch_upsert([data], unique_keys=["registration_number", "name"], commit=commit)
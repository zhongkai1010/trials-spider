"""cde_trials_drug -- Repository"""

from __future__ import annotations

from typing import List

from databse.models import CDETrialDrug
from databse.repositories.base import BaseRepository


class CDETrialsDrugRepository(BaseRepository[CDETrialDrug]):
    model = CDETrialDrug

    def list_by_registration_number(self, reg: str) -> List[CDETrialDrug]:
        return self.list_by(registration_number=reg, limit=-1)

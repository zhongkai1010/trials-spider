"""cde_trials_investigators -- Repository"""

from __future__ import annotations

from typing import List

from databse.models import CDETrialInvestigator
from databse.repositories.base import BaseRepository


class CDETrialsInvestigatorsRepository(BaseRepository[CDETrialInvestigator]):
    model = CDETrialInvestigator

    def list_by_registration_number(self, reg: str) -> List[CDETrialInvestigator]:
        return self.list_by(registration_number=reg, limit=-1)

"""cde_trials_institutions -- Repository"""

from __future__ import annotations

from typing import List

from databse.models import CDETrialInstitution
from databse.repositories.base import BaseRepository


class CDETrialsInstitutionsRepository(BaseRepository[CDETrialInstitution]):
    model = CDETrialInstitution

    def list_by_registration_number(self, reg: str) -> List[CDETrialInstitution]:
        return self.list_by(registration_number=reg, limit=-1)

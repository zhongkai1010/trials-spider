"""cde_trials_sponsors -- Repository"""

from __future__ import annotations

from typing import List

from databse.models import CDETrialSponsor
from databse.repositories.base import BaseRepository


class CDETrialsSponsorsRepository(BaseRepository[CDETrialSponsor]):
    model = CDETrialSponsor

    def list_by_registration_number(self, reg: str) -> List[CDETrialSponsor]:
        return self.list_by(registration_number=reg, limit=-1)

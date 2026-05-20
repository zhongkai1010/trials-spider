"""cde_trials_ethics -- Repository"""

from __future__ import annotations

from typing import List

from databse.models import CDETrialEthic
from databse.repositories.base import BaseRepository


class CDETrialsEthicsRepository(BaseRepository[CDETrialEthic]):
    model = CDETrialEthic

    def list_by_registration_number(self, reg: str) -> List[CDETrialEthic]:
        return self.list_by(registration_number=reg, limit=-1)

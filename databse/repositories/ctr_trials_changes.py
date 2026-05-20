"""ctr_trials_changes -- Repository"""

from typing import List

from databse.models import CTRTrialChange
from databse.repositories.base import BaseRepository


class CTRTrialsChangesRepository(BaseRepository[CTRTrialChange]):
    model = CTRTrialChange

    def list_by_registration_number(self, reg: str) -> List[CTRTrialChange]:
        return self.list_by(registration_number=reg, limit=-1)

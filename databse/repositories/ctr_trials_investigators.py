"""ctr_trials_investigators -- Repository"""

from typing import List

from databse.models import CTRTrialInvestigator
from databse.repositories.base import BaseRepository


class CTRTrialsInvestigatorsRepository(BaseRepository[CTRTrialInvestigator]):
    model = CTRTrialInvestigator

    def list_by_registration_number(self, reg: str) -> List[CTRTrialInvestigator]:
        return self.list_by(registration_number=reg, limit=-1)

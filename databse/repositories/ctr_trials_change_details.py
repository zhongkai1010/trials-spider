"""ctr_trials_change_details -- Repository"""

from typing import List

from databse.models import CTRTrialChangeDetail
from databse.repositories.base import BaseRepository


class CTRTrialsChangeDetailsRepository(BaseRepository[CTRTrialChangeDetail]):
    model = CTRTrialChangeDetail

    def list_by_registration_number(self, reg: str) -> List[CTRTrialChangeDetail]:
        return self.list_by(registration_number=reg, limit=-1)

"""ctr_trials_details -- Repository"""

from typing import Optional

from databse.models import CTRTrialDetail
from databse.repositories.base import BaseRepository


class CTRTrialsDetailsRepository(BaseRepository[CTRTrialDetail]):
    model = CTRTrialDetail

    def get_by_registration_number(self, reg: str) -> Optional[CTRTrialDetail]:
        return self.get_or_none(registration_number=reg)

    def count_not_parsed(self) -> int:
        return self.count(is_parsed=0)

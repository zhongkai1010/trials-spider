"""ctr_trials_institutions -- Repository"""

from typing import List

from databse.models import CTRTrialInstitution
from databse.repositories.base import BaseRepository


class CTRTrialsInstitutionsRepository(BaseRepository[CTRTrialInstitution]):
    model = CTRTrialInstitution

    def list_by_registration_number(self, reg: str) -> List[CTRTrialInstitution]:
        return self.list_by(registration_number=reg, limit=-1)

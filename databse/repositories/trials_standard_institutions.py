"""trials_standard_institutions -- Repository"""

from typing import Optional

from databse.models import TrialStandardInstitution
from databse.repositories.base import BaseRepository


class TrialsStandardInstitutionsRepository(BaseRepository[TrialStandardInstitution]):
    model = TrialStandardInstitution

    def get_by_name(self, name: str) -> Optional[TrialStandardInstitution]:
        return self.get_or_none(name=name)

"""trials_standard_investigators -- Repository"""

from typing import Optional

from databse.models import TrialStandardInvestigator
from databse.repositories.base import BaseRepository


class TrialsStandardInvestigatorsRepository(BaseRepository[TrialStandardInvestigator]):
    model = TrialStandardInvestigator

    def get_by_name(self, name: str) -> Optional[TrialStandardInvestigator]:
        return self.get_or_none(name=name)

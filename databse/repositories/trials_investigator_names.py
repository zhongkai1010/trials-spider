"""trials_investigator_names -- Repository"""

from typing import List

from databse.models import TrialInvestigatorName
from databse.repositories.base import BaseRepository


class TrialsInvestigatorNamesRepository(BaseRepository[TrialInvestigatorName]):
    model = TrialInvestigatorName

    def list_by_name(self, name: str, limit: int = 100) -> List[TrialInvestigatorName]:
        return self.list_by(name=name, limit=limit)

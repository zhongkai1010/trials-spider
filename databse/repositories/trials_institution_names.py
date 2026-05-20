"""trials_institution_names -- Repository"""

from typing import List

from databse.models import TrialInstitutionName
from databse.repositories.base import BaseRepository


class TrialsInstitutionNamesRepository(BaseRepository[TrialInstitutionName]):
    model = TrialInstitutionName

    def list_by_category(self, category: str, limit: int = -1) -> List[TrialInstitutionName]:
        return self.list_by(category=category, limit=limit if limit > 0 else 10000)

    def list_by_source(self, source: str, limit: int = -1) -> List[TrialInstitutionName]:
        return self.list_by(source=source, limit=limit if limit > 0 else 10000)

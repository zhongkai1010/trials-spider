"""trials_institution_similarity -- Repository"""

from typing import List

from sqlalchemy import select

from databse.models import TrialInstitutionSimilarity
from databse.repositories.base import BaseRepository


class TrialsInstitutionSimilarityRepository(BaseRepository[TrialInstitutionSimilarity]):
    model = TrialInstitutionSimilarity

    def list_by_source_name(self, name: str, limit: int = 20) -> List[TrialInstitutionSimilarity]:
        stmt = (
            select(self.model).where(self.model.source_name == name).order_by(self.model.similarity.desc()).limit(limit)
        )

        return list(self.session.execute(stmt).scalars().all())

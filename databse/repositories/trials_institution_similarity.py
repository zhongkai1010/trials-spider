"""trials_institution_similarity -- Repository

迁移自 ``apps/institution/database/trials_institution_similarity.py``

"""

from typing import Any, Dict, List

from sqlalchemy import select, text

from databse.models import TrialInstitutionSimilarity
from databse.repositories.base import BaseRepository


class TrialsInstitutionSimilarityRepository(BaseRepository[TrialInstitutionSimilarity]):
    model = TrialInstitutionSimilarity

    def list_by_source_name(self, name: str, limit: int = 20) -> List[TrialInstitutionSimilarity]:

        stmt = (
            select(self.model).where(self.model.source_name == name).order_by(self.model.similarity.desc()).limit(limit)
        )

        return list(self.session.execute(stmt).scalars().all())

    def fetch_followup_deduped_rows_all(
        self,
        similarity_followup_above: float,
    ) -> List[Dict[str, Any]]:
        """一次性查询待后续处理的 similarity 记录（按 source_name 去重）.

        规则：相同 source_name 只保留相似度最高的一条.

        Args:
            similarity_followup_above: 相似度阈值

        Returns:
            每行含 id, source_name, target_id, similarity
        """
        sql = text("""
            SELECT id, source_name, target_id, similarity
            FROM (
                SELECT id, source_name, target_id, similarity,
                       ROW_NUMBER() OVER (
                           PARTITION BY source_name
                           ORDER BY similarity DESC, id ASC
                       ) AS rn
                FROM trials_institution_similarity
                WHERE similarity >= :threshold
                  AND TRIM(COALESCE(source_province, '')) != ''
                  AND TRIM(COALESCE(target_province, '')) != ''
                  AND TRIM(source_province) = TRIM(target_province)
                  AND target_id IS NOT NULL
            ) ranked
            WHERE rn = 1
            ORDER BY similarity DESC, id ASC
        """)
        rows = self.session.execute(sql, {"threshold": similarity_followup_above}).fetchall()
        return [{"id": r[0], "source_name": r[1], "target_id": r[2], "similarity": r[3]} for r in rows]

    def clear(self) -> int:
        """TBD."""
        count = self.count_all()
        self.session.query(self.model).delete()
        self.session.commit()
        return count

"""trials_institution_similarity -- Repository

迁移自 ``apps/institution/database/trials_institution_similarity.py``

"""

from typing import Any, Dict, Iterable, List, Sequence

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
        """清空表并返回删除前的记录数."""
        count = self.count_all()
        self.session.query(self.model).delete()
        self.session.commit()
        return count

    def insert_similarity_rows(
        self,
        rows: Iterable[Sequence[object]],
        *,
        is_sync: int = 0,
    ) -> int:
        """批量插入相似度结果.

        每项为:
        (source_name, source_name_len, source_province, source_city, source_district,
         target_name, target_name_len, target_province, target_city, target_district,
         similarity, source, third_party_id, target_id)
        """
        is_sync_value = 1 if int(is_sync) == 1 else 0
        objs: list[TrialInstitutionSimilarity] = []
        for row in rows:
            t = tuple(row)
            if len(t) < 14:
                continue
            objs.append(
                self.model(
                    source_name=str(t[0] or ""),
                    source_name_len=t[1],
                    source_province=t[2],
                    source_city=t[3],
                    source_district=t[4],
                    target_name=str(t[5] or ""),
                    target_name_len=t[6],
                    target_province=t[7],
                    target_city=t[8],
                    target_district=t[9],
                    similarity=t[10],
                    source=t[11],
                    third_party_id=t[12],
                    target_id=t[13],
                    is_sync=is_sync_value,
                )
            )
        if not objs:
            return 0
        self.session.add_all(objs)
        self.session.commit()
        return len(objs)

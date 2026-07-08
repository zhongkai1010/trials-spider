"""trials_institution_similarity -- Repository

迁移自 ``apps/institution/database/trials_institution_similarity.py``

"""

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import select, text

from database.models import TrialInstitutionSimilarity
from database.repositories.base import BaseRepository


class TrialsInstitutionSimilarityRepository(BaseRepository[TrialInstitutionSimilarity]):
    model = TrialInstitutionSimilarity

    def list_by_source_name(self, name: str, limit: int = 20) -> list[TrialInstitutionSimilarity]:
        """按来源名称查询相似度记录列表。"""
        stmt = select(self.model).where(self.model.source_name == name).order_by(self.model.similarity.desc()).limit(limit)

        return list(self.session.execute(stmt).scalars().all())

    def fetch_followup_deduped_rows_all(
        self,
        similarity_followup_above: float,
    ) -> list[dict[str, Any]]:
        """一次性查询待后续处理的 similarity 记录（按 source_name 去重）.

        过滤规则:
        - ``similarity >= similarity_followup_above``
        - ``source_province`` / ``target_province`` 均非空且 trim 后相等
        - ``target_name`` 非空（``trials_institution.name``）
        - 相同 ``source_name`` 只保留相似度最高的一条

        Args:
            similarity_followup_above: 相似度阈值（含等于）

        Returns:
            每行含 id, name, source_name, target_name, similarity
        """
        sql = text("""
            SELECT id, name, source_name, target_name, similarity
            FROM (
                SELECT id, name, source_name, target_name, similarity,
                       ROW_NUMBER() OVER (
                           PARTITION BY source_name
                           ORDER BY similarity DESC, id ASC
                       ) AS rn
                FROM trials_institution_similarity
                WHERE similarity >= :threshold
                  AND TRIM(COALESCE(source_province, '')) != ''
                  AND TRIM(COALESCE(target_province, '')) != ''
                  AND TRIM(source_province) = TRIM(target_province)
                  AND target_name IS NOT NULL
            ) ranked
            WHERE rn = 1
            ORDER BY similarity DESC, id ASC
        """)
        rows = self.session.execute(sql, {"threshold": similarity_followup_above}).fetchall()
        return [{"id": r[0], "name": r[1], "source_name": r[2], "target_name": r[3], "similarity": r[4]} for r in rows]

    def clear(self) -> int:
        """清空表并返回删除前的记录数."""
        count = self.count_all()
        self.session.query(self.model).delete()
        self._finalize(commit=True)
        return count

    def insert_similarity_rows(
        self,
        rows: Iterable[Sequence[object]],
    ) -> int:
        """批量插入相似度结果.

        每项为:
        (name, source_name, source_name_len, source_province, source_city, source_district,
         target_aliase_name, target_aliase_name_len, target_province, target_city, target_district,
         similarity, source, third_party_id, target_name)
        target_name 为 ``trials_institution.name``。
        """
        objs: list[TrialInstitutionSimilarity] = []
        for row in rows:
            t = tuple(row)
            if len(t) < 15:
                continue
            target_institution_name = str(t[14] or "").strip() or None
            objs.append(
                self.model(
                    name=str(t[0] or ""),
                    source_name=str(t[1] or ""),
                    source_name_len=t[2],
                    source_province=t[3],
                    source_city=t[4],
                    source_district=t[5],
                    target_aliase_name=str(t[6] or ""),
                    target_aliase_name_len=t[7],
                    target_province=t[8],
                    target_city=t[9],
                    target_district=t[10],
                    similarity=t[11],
                    source=t[12],
                    third_party_id=t[13],
                    target_name=target_institution_name,
                )
            )
        if not objs:
            return 0
        self.session.add_all(objs)
        self._finalize(commit=True)
        return len(objs)

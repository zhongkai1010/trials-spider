"""trials_institution_similarity -- Repository

迁移自 ``apps/institution/database/trials_institution_similarity.py``

"""

import json
from collections.abc import Iterable, Mapping, Sequence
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
        """一次性查询待后续处理的 similarity 记录（按 source_name + source_province 去重）.

        过滤规则:
        - ``similarity >= similarity_followup_above``
        - ``source_province`` / ``target_province`` 均非空且 trim 后相等
        - ``target_name`` 非空（``trials_institution.name``）
        - 相同 ``source_name + source_province`` 只保留相似度最高的一条

        Args:
            similarity_followup_above: 相似度阈值（含等于）

        Returns:
            每行含 id/name/source_name/source_province/source_city/source_district/target_name/similarity
        """
        sql = text("""
            SELECT id, name, source_name, source_province, source_city, source_district, target_name, similarity
            FROM (
                SELECT id, name, source_name, source_province, source_city, source_district, target_name, similarity,
                       ROW_NUMBER() OVER (
                           PARTITION BY source_name, source_province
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
        return [
            {
                "id": r[0],
                "name": r[1],
                "source_name": r[2],
                "source_province": r[3],
                "source_city": r[4],
                "source_district": r[5],
                "target_name": r[6],
                "similarity": r[7],
            }
            for r in rows
        ]

    def fetch_auto_apply_rows(
        self,
        *,
        same_city_threshold: float,
        same_province_threshold: float,
        min_score_gap: float,
    ) -> list[dict[str, Any]]:
        """查询可自动落库的增强版 similarity 记录。

        Args:
            same_city_threshold: 同城自动落库阈值。
            same_province_threshold: 同省自动落库阈值。
            min_score_gap: 第一名与第二名最小分差。

        Returns:
            满足 rank、歧义、地区和分差条件的记录列表。
        """
        sql = text("""
            SELECT
                id, name, source_name, source_province, source_city, source_district,
                target_name, similarity, region_match_level, score_gap_to_next
            FROM trials_institution_similarity
            WHERE COALESCE(rank_no, 1) = 1
              AND COALESCE(is_ambiguous, 0) = 0
              AND target_name IS NOT NULL
              AND TRIM(COALESCE(source_province, '')) != ''
              AND TRIM(COALESCE(target_province, '')) != ''
              AND TRIM(source_province) = TRIM(target_province)
              AND COALESCE(score_gap_to_next, 1.0) >= :min_score_gap
              AND (
                    (region_match_level = 'same_city' AND similarity >= :same_city_threshold)
                 OR (region_match_level = 'same_province' AND similarity >= :same_province_threshold)
              )
            ORDER BY similarity DESC, id ASC
        """)
        params = {
            "same_city_threshold": same_city_threshold,
            "same_province_threshold": same_province_threshold,
            "min_score_gap": min_score_gap,
        }
        rows = self.session.execute(sql, params).fetchall()
        return [
            {
                "id": r[0],
                "name": r[1],
                "source_name": r[2],
                "source_province": r[3],
                "source_city": r[4],
                "source_district": r[5],
                "target_name": r[6],
                "similarity": r[7],
                "region_match_level": r[8],
                "score_gap_to_next": r[9],
            }
            for r in rows
        ]

    def delete_by_ids(self, ids: Sequence[int]) -> int:
        """按主键列表删除相似度记录。

        Args:
            ids: 相似度记录 ID 列表。

        Returns:
            删除行数。
        """
        valid_ids = sorted({row_id for row_id in ids if (row_id or 0) > 0})
        if not valid_ids:
            return 0
        deleted = self.session.query(self.model).filter(self.model.id.in_(valid_ids)).delete(synchronize_session=False)
        if deleted:
            self._finalize(commit=True)
        return deleted or 0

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
        dict_rows: list[dict[str, Any]] = []
        for row in rows:
            t = tuple(row)
            if len(t) < 15:
                continue
            dict_rows.append(
                {
                    "name": t[0],
                    "source_name": t[1],
                    "source_name_len": t[2],
                    "source_province": t[3],
                    "source_city": t[4],
                    "source_district": t[5],
                    "target_aliase_name": t[6],
                    "target_aliase_name_len": t[7],
                    "target_province": t[8],
                    "target_city": t[9],
                    "target_district": t[10],
                    "similarity": t[11],
                    "source": t[12],
                    "third_party_id": t[13],
                    "target_name": str(t[14] or "").strip() or None,
                }
            )
        return self.insert_similarity_candidates(dict_rows)

    def insert_similarity_candidates(
        self,
        rows: Iterable[Mapping[str, Any]],
    ) -> int:
        """批量插入增强版相似度候选结果。

        Args:
            rows: 每项为相似度候选字段字典。

        Returns:
            实际插入行数。
        """
        objs: list[TrialInstitutionSimilarity] = []
        for row in rows:
            target_institution_name = str(row.get("target_name") or "").strip() or None
            penalty_reasons = row.get("penalty_reasons")
            penalty_reasons_json = (
                json.dumps(penalty_reasons, ensure_ascii=False)
                if isinstance(penalty_reasons, list)
                else str(penalty_reasons or "").strip() or None
            )
            objs.append(
                self.model(
                    name=str(row.get("name") or ""),
                    source_name=str(row.get("source_name") or ""),
                    source_name_len=row.get("source_name_len"),
                    source_province=row.get("source_province"),
                    source_city=row.get("source_city"),
                    source_district=row.get("source_district"),
                    target_aliase_name=str(row.get("target_aliase_name") or ""),
                    target_aliase_name_len=row.get("target_aliase_name_len"),
                    target_province=row.get("target_province"),
                    target_city=row.get("target_city"),
                    target_district=row.get("target_district"),
                    similarity=row.get("similarity"),
                    target_clean_name=row.get("target_clean_name"),
                    alias_type=row.get("alias_type"),
                    raw_similarity=row.get("raw_similarity"),
                    adjusted_similarity=row.get("adjusted_similarity"),
                    region_match_level=row.get("region_match_level"),
                    is_ambiguous=row.get("is_ambiguous"),
                    penalty_reasons=penalty_reasons_json,
                    rank_no=row.get("rank_no"),
                    score_gap_to_next=row.get("score_gap_to_next"),
                    project_count=row.get("project_count"),
                    source=row.get("source"),
                    third_party_id=row.get("third_party_id"),
                    target_name=target_institution_name,
                )
            )
        if not objs:
            return 0
        self.session.add_all(objs)
        self._finalize(commit=True)
        return len(objs)

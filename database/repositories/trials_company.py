"""trials_company -- Repository

标准企业表按 (name, clean_name) upsert
"""

from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from common.json_utils import merge_aliases_cn_json
from database.models import TrialCompany
from database.repositories.base import BaseRepository
from database.utils import retry_on_database_lock

CN_MATCH_CATEGORIES: tuple[str, ...] = ("cn_pure", "cn_eng_mixed")
_CHINESE_CHAR_GLOB = "*[\u4e00-\u9fff]*"
NMPA_DETAIL_FIELD_NAMES: tuple[str, ...] = (
    "country",
    "province",
    "city",
    "district",
    "address",
    "license_number",
    "unified_social_credit_code",
    "classification_code",
    "legal_representative",
    "enterprise_principal",
    "quality_principal",
    "production_principal",
    "quality_authorized_person",
    "production_scope",
    "issuing_authority",
    "valid_until",
    "issue_date",
    "remarks",
    "license_status",
)

_BATCH_COMMIT_LOCK = threading.RLock()


class TrialCompanyRepository(BaseRepository[TrialCompany]):
    """标准企业表 Repository."""

    model = TrialCompany

    def upsert_record(
        self,
        name: str,
        clean_name: str,
        aliases: str | None = None,
        category: str | None = None,
        is_manual: int = 0,
    ) -> str:
        """按 (name, clean_name) upsert 标准企业记录.

        存在时合并 aliases（去重追加），is_manual=1 时跳过。
        不存在时新增一条完整记录。

        Args:
            name: 企业名称
            clean_name: 清洗后名称
            aliases: 别名 JSON 数组字符串
            category: 语言分类
            is_manual: 是否手动录入（0/1）

        Returns:
            "inserted" 表示新增，"updated" 表示更新，"skipped" 表示跳过
        """
        n = (name or "").strip()
        cn = (clean_name or "").strip()
        if not n:
            return "skipped"

        existing = self.get_or_none(name=n, clean_name=cn)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            if aliases is not None:
                existing_aliases = getattr(existing, "aliases") or ""
                merged = existing_aliases
                for alias in self._parse_aliases_list(aliases):
                    merged = merge_aliases_cn_json(merged, alias)
                setattr(existing, "aliases", merged)
            if category is not None:
                setattr(existing, "category", category)
            setattr(existing, "is_manual", is_manual)
            self._finalize(commit=True)
            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=cn,
                    aliases=aliases,
                    category=category,
                    is_manual=is_manual,
                )
            )
            self._finalize(commit=True)
            return "inserted"

    def batch_upsert_standard(
        self,
        records: list[dict[str, Any]],
        *,
        is_manual: int = 0,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> dict[str, int]:
        """批量 upsert 标准企业记录，减少逐组 commit.

        Args:
            records: 每项含 name、clean_name、aliases、category。
            is_manual: 是否手动维护标记。
            max_retries: database locked 最大重试次数。
            retry_delay: 重试间隔秒数。

        Returns:
            ``{"inserted": x, "updated": y, "skipped": z}``。
        """
        if not records:
            return {"inserted": 0, "updated": 0, "skipped": 0}

        stats = {"inserted": 0, "updated": 0, "skipped": 0}

        def _write() -> None:
            local_stats = {"inserted": 0, "updated": 0, "skipped": 0}
            for record in records:
                result = self._upsert_standard_in_session(record, is_manual=is_manual)
                local_stats[result] += 1
            self._finalize(commit=True)
            stats.update(local_stats)

        try:
            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _write,
                    desc="trials_company.batch_upsert_standard",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
        except IntegrityError:
            self.session.rollback()
            return self._batch_upsert_standard_one_by_one(
                records,
                is_manual=is_manual,
                max_retries=max_retries,
                retry_delay=retry_delay,
            )
        return stats

    def _batch_upsert_standard_one_by_one(
        self,
        records: list[dict[str, Any]],
        *,
        is_manual: int,
        max_retries: int,
        retry_delay: float,
    ) -> dict[str, int]:
        """批量唯一约束冲突后逐条回退写入。"""
        stats = {"inserted": 0, "updated": 0, "skipped": 0}
        for record in records:

            def _one() -> None:
                local_result = {"value": "skipped"}
                result = self._upsert_standard_in_session(record, is_manual=is_manual)
                local_result["value"] = result
                if result != "skipped":
                    self._finalize(commit=True)
                stats[local_result["value"]] += 1

            with _BATCH_COMMIT_LOCK:
                retry_on_database_lock(
                    _one,
                    desc="trials_company.batch_upsert_standard-fallback",
                    max_retries=max_retries,
                    retry_delay=retry_delay,
                )
        return stats

    def _upsert_standard_in_session(
        self,
        record: dict[str, Any],
        *,
        is_manual: int,
    ) -> str:
        """在当前 session 内 upsert 一条标准企业记录，不主动 commit。"""
        name = str(record.get("name") or "").strip()
        clean_name = str(record.get("clean_name") or "").strip()
        aliases = record.get("aliases")
        category = record.get("category")
        if not name:
            return "skipped"

        existing = self.get_or_none(name=name, clean_name=clean_name)
        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
            if aliases is not None:
                merged = getattr(existing, "aliases") or ""
                for alias in self._parse_aliases_list(str(aliases)):
                    merged = merge_aliases_cn_json(merged, alias)
                setattr(existing, "aliases", merged)
            if category is not None:
                setattr(existing, "category", category)
            setattr(existing, "is_manual", is_manual)
            return "updated"

        self.session.add(
            self.model(
                name=name,
                clean_name=clean_name,
                aliases=aliases,
                category=category,
                is_manual=is_manual,
            )
        )
        return "inserted"

    def count_cn_match_candidates(
        self,
        *,
        is_manual: int = 0,
        match_status: int = 0,
        categories: tuple[str, ...] = CN_MATCH_CATEGORIES,
        require_clean_name_chinese: bool = False,
    ) -> int:
        """统计 cn_match 候选记录总数.

        Args:
            is_manual: 是否手动录入（0/1），默认 0
            match_status: NMPA 匹配状态（0 未匹配 / 1 已匹配），默认 0
            categories: 语言分类列表，默认 cn_pure / cn_eng_mixed

        Returns:
            符合条件的记录总数
        """
        return (
            self.session.query(self.model)
            .filter(
                *self._cn_match_candidate_filters(
                    is_manual=is_manual,
                    match_status=match_status,
                    categories=categories,
                    require_clean_name_chinese=require_clean_name_chinese,
                )
            )
            .count()
        )

    def get_cn_match_candidate_id_bounds(
        self,
        *,
        is_manual: int = 0,
        match_status: int = 0,
        categories: tuple[str, ...] = CN_MATCH_CATEGORIES,
        require_clean_name_chinese: bool = False,
    ) -> tuple[int, int] | None:
        """获取 cn_match 候选记录 id 边界。"""
        row = (
            self.session.query(func.min(self.model.id), func.max(self.model.id))
            .filter(
                *self._cn_match_candidate_filters(
                    is_manual=is_manual,
                    match_status=match_status,
                    categories=categories,
                    require_clean_name_chinese=require_clean_name_chinese,
                )
            )
            .one()
        )
        min_id, max_id = row
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def fetch_cn_match_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        is_manual: int = 0,
        match_status: int = 0,
        categories: tuple[str, ...] = CN_MATCH_CATEGORIES,
        require_clean_name_chinese: bool = False,
    ) -> list[dict[str, Any]]:
        """分页查询 cn_match 候选记录.

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数
            is_manual: 是否手动录入（0/1），默认 0
            match_status: NMPA 匹配状态（0 未匹配 / 1 已匹配），默认 0
            categories: 语言分类列表，默认 cn_pure / cn_eng_mixed

        Returns:
            字典列表，每条包含 id、name、clean_name、category 字段
        """
        rows = (
            self.session.query(self.model)
            .filter(
                *self._cn_match_candidate_filters(
                    is_manual=is_manual,
                    match_status=match_status,
                    categories=categories,
                    require_clean_name_chinese=require_clean_name_chinese,
                )
            )
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
            }
            for r in rows
        ]

    def fetch_cn_match_candidates_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
        is_manual: int = 0,
        match_status: int = 0,
        categories: tuple[str, ...] = CN_MATCH_CATEGORIES,
        require_clean_name_chinese: bool = False,
    ) -> list[dict[str, Any]]:
        """按 id 窗口 keyset 查询 cn_match 候选记录。"""
        rows = (
            self.session.query(self.model)
            .filter(
                *self._cn_match_candidate_filters(
                    is_manual=is_manual,
                    match_status=match_status,
                    categories=categories,
                    require_clean_name_chinese=require_clean_name_chinese,
                ),
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
            }
            for r in rows
        ]

    def _cn_match_candidate_filters(
        self,
        *,
        is_manual: int,
        match_status: int,
        categories: tuple[str, ...],
        require_clean_name_chinese: bool,
    ) -> list[Any]:
        """组装 cn_match 候选记录的公共过滤条件。"""
        filters: list[Any] = [
            self.model.is_manual == is_manual,
            self.model.match_status == match_status,
            self.model.category.in_(categories),
        ]
        if require_clean_name_chinese:
            filters.extend(
                [
                    self.model.clean_name.isnot(None),
                    self.model.clean_name.op("GLOB")(_CHINESE_CHAR_GLOB),
                ]
            )
        return filters

    def finish_cn_match_attempt(
        self,
        record_id: int,
        *,
        matched_f0: str | None = None,
        detail_fields: dict[str, str] | None = None,
    ) -> bool:
        """完成一次 cn_match_nmpa 尝试：将 match_status 置 1，并回写 NMPA 匹配结果.

        Args:
            record_id: 记录主键 id
            matched_f0: NMPA 匹配到的 f0；为空表示未匹配到。匹配成功时只更新 name，不改 clean_name。
            detail_fields: NMPA 详情页解析字段；仅白名单字段会被回写

        Returns:
            更新成功返回 True，记录不存在返回 False
        """
        row = self.session.query(self.model).filter(self.model.id == record_id).first()
        if not row:
            return False

        setattr(row, "match_status", 1)
        matched = (matched_f0 or "").strip()
        if matched:
            setattr(row, "name", matched)
            setattr(row, "is_manual", 1)
        for field_name, value in (detail_fields or {}).items():
            if field_name not in NMPA_DETAIL_FIELD_NAMES:
                continue
            text = value or "".strip()
            if text or field_name in {"city", "district"}:
                setattr(row, field_name, text)
        self._finalize(commit=True)
        return True

    @staticmethod
    def _parse_aliases_list(raw: str) -> list[str]:
        """将别名原始字符串解析为字符串列表.

        Args:
            raw: 原始别名字符串（可能是 JSON 数组或纯文本）

        Returns:
            去重去空的别名列表
        """
        import json

        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
        s = raw.strip()
        return [s] if s else []

    def fetch_all_for_alias_cn_match(self) -> list[dict[str, Any]]:
        """展开 trials_company.aliases，供 10_cn_match 按 alias 命中标准企业.

        仅将 ``aliases`` JSON 数组中的项作为可匹配键，不含标准表 ``name`` / ``clean_name`` 自身。

        Returns:
            字典列表，每项含 ``alias`` 及对应标准企业字段。
        """
        rows = self.session.query(self.model).all()
        result: list[dict[str, Any]] = []
        for row in rows:
            base = {
                "standard_id": int(getattr(row, "id") or 0),
                "name": str(getattr(row, "name") or "").strip(),
                "clean_name": str(getattr(row, "clean_name") or "").strip(),
                "category": str(getattr(row, "category") or "").strip() or None,
                "country": str(getattr(row, "country") or "").strip() or None,
                "province": str(getattr(row, "province") or "").strip() or None,
                "city": str(getattr(row, "city") or "").strip() or None,
                "district": str(getattr(row, "district") or "").strip() or None,
                "address": str(getattr(row, "address") or "").strip() or None,
                "is_manual": int(getattr(row, "is_manual") or 0),
            }
            for alias in self._parse_aliases_list(str(getattr(row, "aliases") or "")):
                result.append({"alias": alias, **base})
        return result

    def build_alias_index(self) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """展开 aliases 并构建去重索引，供 aliases 完全匹配场景使用."""
        from database.alias_index import build_alias_index

        alias_rows = self.fetch_all_for_alias_cn_match()
        return alias_rows, build_alias_index(alias_rows)

    def fetch_all_for_cn_match(self) -> list[dict[str, Any]]:
        """查询标准企业全量记录并展开 aliases，供 cn_match 构建索引.

        Returns:
            字典列表，每项含 raw_clean_name 及标准企业字段
        """
        import json

        rows = self.session.query(self.model).all()
        result: list[dict[str, Any]] = []
        for row in rows:
            name = str(getattr(row, "name") or "").strip()
            clean_name = str(getattr(row, "clean_name") or "").strip()
            country = str(getattr(row, "country") or "").strip() or None
            province = str(getattr(row, "province") or "").strip() or None
            city = str(getattr(row, "city") or "").strip() or None
            district = str(getattr(row, "district") or "").strip() or None
            address = str(getattr(row, "address") or "").strip() or None

            aliases_list: list[str] = []
            aliases_raw = str(getattr(row, "aliases") or "").strip()
            if aliases_raw:
                try:
                    parsed = json.loads(aliases_raw)
                    if isinstance(parsed, list):
                        aliases_list = [str(item).strip() for item in parsed if str(item).strip()]
                except Exception:
                    pass

            candidate_names = [clean_name, name, *aliases_list]
            seen: set[str] = set()
            for raw_clean_name in candidate_names:
                if not raw_clean_name or raw_clean_name in seen:
                    continue
                seen.add(raw_clean_name)
                result.append(
                    {
                        "raw_clean_name": raw_clean_name,
                        "name": name,
                        "clean_name": clean_name,
                        "country": country,
                        "province": province,
                        "city": city,
                        "district": district,
                        "address": address,
                    }
                )
        return result

    def list_clean_name_region_rows(self) -> list[dict[str, Any]]:
        """查询全部标准企业的 clean_name 与地区字段，供申办方统计回填。"""
        rows = (
            self.session.query(
                self.model.clean_name,
                self.model.country,
                self.model.province,
                self.model.city,
                self.model.district,
            )
            .all()
        )
        return [
            {
                "clean_name": str(row[0] or "").strip(),
                "country": row[1],
                "province": row[2],
                "city": row[3],
                "district": row[4],
            }
            for row in rows
            if str(row[0] or "").strip()
        ]

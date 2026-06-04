"""trials_standard_company -- Repository

标准企业表按 (name, clean_name) upsert
"""

from __future__ import annotations

from typing import Any

from common.json_utils import merge_aliases_cn_json
from database.models import TrialStandardCompany
from database.repositories.base import BaseRepository

CN_MATCH_CATEGORIES: tuple[str, ...] = ("cn_pure", "cn_eng_mixed")


class TrialStandardCompanyRepository(BaseRepository[TrialStandardCompany]):
    """标准企业表 Repository."""

    model = TrialStandardCompany

    def upsert(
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

    def count_cn_match_candidates(
        self,
        *,
        is_manual: int = 0,
        match_status: int = 0,
        categories: tuple[str, ...] = CN_MATCH_CATEGORIES,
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
                self.model.is_manual == is_manual,
                self.model.match_status == match_status,
                self.model.category.in_(categories),
            )
            .count()
        )

    def fetch_cn_match_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        is_manual: int = 0,
        match_status: int = 0,
        categories: tuple[str, ...] = CN_MATCH_CATEGORIES,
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
                self.model.is_manual == is_manual,
                self.model.match_status == match_status,
                self.model.category.in_(categories),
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

    def finish_cn_match_attempt(
        self,
        record_id: int,
        *,
        matched_f0: str | None = None,
    ) -> bool:
        """完成一次 cn_match 尝试：将 match_status 置 1，匹配成功时回写 clean_name.

        Args:
            record_id: 记录主键 id
            matched_f0: NMPA 匹配到的 f0；为空表示未匹配到

        Returns:
            更新成功返回 True，记录不存在返回 False
        """
        row = self.session.query(self.model).filter(self.model.id == record_id).first()
        if not row:
            return False

        setattr(row, "match_status", 1)
        matched = (matched_f0 or "").strip()
        if matched:
            setattr(row, "clean_name", matched)
            setattr(row, "is_manual", 1)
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

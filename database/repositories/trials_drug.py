"""trials_drug -- Repository

标准药品表按 (name, clean_name) upsert
"""

from __future__ import annotations

from typing import Any

from common.json_utils import merge_aliases_cn_json
from database.models import TrialDrug
from database.repositories.base import BaseRepository


class TrialDrugRepository(BaseRepository[TrialDrug]):
    """标准药品表 Repository."""

    model = TrialDrug

    def upsert_record(
        self,
        name: str,
        clean_name: str,
        aliases: str | None = None,
        is_manual: int = 0,
    ) -> str:
        """按 (name, clean_name) upsert 标准药品记录.

        存在时合并 aliases（去重追加），is_manual=1 时跳过。
        不存在时新增一条完整记录。

        Args:
            name: 药品名称
            clean_name: 清洗后名称
            aliases: 别名 JSON 数组字符串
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
            setattr(existing, "is_manual", is_manual)
            self._finalize(commit=True)
            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=cn,
                    aliases=aliases,
                    is_manual=is_manual,
                )
            )
            self._finalize(commit=True)
            return "inserted"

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
        """展开 trials_drug.aliases，供 aliases 完全匹配场景使用.

        仅将 ``aliases`` JSON 数组中的项作为可匹配键，不含标准表 ``name`` / ``clean_name`` 自身。

        Returns:
            字典列表，每项含 ``alias`` 及对应标准药品字段。
        """
        rows = self.session.query(self.model).all()
        result: list[dict[str, Any]] = []
        for row in rows:
            base = {
                "standard_id": int(getattr(row, "id") or 0),
                "name": str(getattr(row, "name") or "").strip(),
                "clean_name": str(getattr(row, "clean_name") or "").strip(),
                "drug_type": str(getattr(row, "drug_type") or "").strip() or None,
                "dosage_form": str(getattr(row, "dosage_form") or "").strip() or None,
                "specification": str(getattr(row, "specification") or "").strip() or None,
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
        """查询标准药品全量记录并展开 aliases，供 cn_match 构建索引.

        Returns:
            字典列表，每项含 raw_clean_name 及标准药品字段
        """
        import json

        rows = self.session.query(self.model).all()
        result: list[dict[str, Any]] = []
        for row in rows:
            name = str(getattr(row, "name") or "").strip()
            clean_name = str(getattr(row, "clean_name") or "").strip()
            drug_type = str(getattr(row, "drug_type") or "").strip() or None
            dosage_form = str(getattr(row, "dosage_form") or "").strip() or None
            specification = str(getattr(row, "specification") or "").strip() or None
            is_manual = int(getattr(row, "is_manual") or 0)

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
                        "drug_type": drug_type,
                        "dosage_form": dosage_form,
                        "specification": specification,
                        "is_manual": is_manual,
                    }
                )
        return result

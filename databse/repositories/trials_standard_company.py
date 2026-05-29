"""trials_standard_company -- Repository

标准企业表按 (name, clean_name) upsert
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from common.json_utils import merge_aliases_cn_json
from databse.models import TrialStandardCompany
from databse.repositories.base import BaseRepository


class TrialStandardCompanyRepository(BaseRepository[TrialStandardCompany]):
    """标准企业表 Repository."""

    model = TrialStandardCompany

    def upsert(
        self,
        name: str,
        clean_name: str,
        aliases: Optional[str] = None,
        category: Optional[str] = None,
        is_manual: int = 0,
    ) -> bool:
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
            True 表示 upsert 成功，False 表示 name 为空
        """
        n = (name or "").strip()
        cn = (clean_name or "").strip()
        if not n:
            return False

        existing = self.get_or_none(name=n, clean_name=cn)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return True
            if aliases is not None:
                existing_aliases = getattr(existing, "aliases") or ""
                merged = existing_aliases
                for alias in self._parse_aliases_list(aliases):
                    merged = merge_aliases_cn_json(merged, alias)
                setattr(existing, "aliases", merged)
            if category is not None:
                setattr(existing, "category", category)
            setattr(existing, "is_manual", is_manual)
            self.session.commit()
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
            self.session.commit()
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

    def fetch_all_for_cn_match(self) -> List[Dict[str, Any]]:
        """查询标准企业全量记录并展开 aliases，供 cn_match 构建索引.

        Returns:
            字典列表，每项含 raw_clean_name 及标准企业字段
        """
        import json

        rows = self.session.query(self.model).all()
        result: List[Dict[str, Any]] = []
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

"""trials_standard_company -- Repository

标准企业表按 (name, clean_name) upsert
"""

from __future__ import annotations

from typing import Optional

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
        is_manual: int = 0,
    ) -> bool:
        """按 (name, clean_name) upsert 标准企业记录.

        存在时合并 aliases（去重追加），is_manual=1 时跳过。
        不存在时新增一条完整记录。

        Args:
            name: 企业名称
            clean_name: 清洗后名称
            aliases: 别名 JSON 数组字符串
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
            setattr(existing, "is_manual", is_manual)
            self.session.commit()
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=cn,
                    aliases=aliases,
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

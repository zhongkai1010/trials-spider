"""trials_standard_ethic_committee -- Repository

标准伦理委员会表按 (name, clean_name) upsert
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from common.json_utils import merge_aliases_cn_json
from databse.models import TrialStandardEthicCommittee
from databse.repositories.base import BaseRepository


class TrialStandardEthicCommitteeRepository(BaseRepository[TrialStandardEthicCommittee]):
    model = TrialStandardEthicCommittee

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数.

        查询 trials_standard_ethic_committee 表中 is_manual == 0 的记录数。

        Returns:
            非手动记录总数
        """
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """分页查询 is_manual=0 的记录.

        按 id 升序分页查询 is_manual=0 的记录。

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            字典列表，每条包含 id 和 clean_name 字段
        """
        rows = (
            self.session.query(self.model)
            .filter(self.model.is_manual == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "clean_name": str(getattr(r, "clean_name") or ""),
            }
            for r in rows
        ]

    def update_clean_name_and_set_manual(self, record_id: int, clean_name: str) -> None:
        """更新 clean_name 并标记 is_manual=1.

        按主键 id 查询记录，更新 clean_name 字段并将 is_manual 置为 1，
        然后提交事务。

        Args:
            record_id: 记录主键 id
            clean_name: 新的清洗后名称
        """
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", 1)
            self.session.commit()

    def build_alias_to_clean_name_map(self) -> Dict[str, str]:
        """构建 alias → clean_name 的映射表.

        遍历所有标准伦理委员会记录，将 aliases JSON 数组中的每一项
        映射到其对应的 clean_name。

        Returns:
            key 为别名（aliases 数组中的每一项），
            value 为对应 clean_name 的映射字典
        """
        rows = self.session.query(self.model).all()
        mapping: Dict[str, str] = {}
        for r in rows:
            clean_name = str(getattr(r, "clean_name") or "").strip()
            if not clean_name:
                continue
            aliases_raw = str(getattr(r, "aliases") or "").strip()
            if not aliases_raw:
                continue
            try:
                parsed = json.loads(aliases_raw)
            except Exception:
                continue
            if not isinstance(parsed, list):
                continue
            for alias in parsed:
                if not isinstance(alias, str):
                    continue
                a = alias.strip()
                if a and a not in mapping:
                    mapping[a] = clean_name
        return mapping

    def upsert(
        self,
        name: str,
        clean_name: str,
        aliases: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        contacts_json: Optional[str] = None,
        is_manual: int = 0,
        is_sync: int = 0,
    ) -> bool:
        """按 (name, clean_name) upsert 标准伦理委员会记录.

        如果记录已存在且 is_manual=1 则跳过（不覆盖手动维护的数据）。
        存在时合并 aliases（去重追加）、省市区地址字段用空优先策略填充、
        contacts 按 contact_name 去重合并。
        不存在时新增一条完整记录。

        Args:
            name: 伦理委员会名称
            clean_name: 清洗后名称
            aliases: 别名 JSON 数组字符串
            province: 省
            city: 市
            district: 区
            address: 地址
            contacts_json: 联系人 JSON 数组字符串
            is_manual: 是否手动录入（0/1）
            is_sync: 是否已同步（0/1）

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
                new_list = self._parse_aliases_list(aliases)
                merged = existing_aliases
                for alias in new_list:
                    merged = merge_aliases_cn_json(merged, alias)
                setattr(existing, "aliases", merged)
            if province is not None:
                self._fill_if_not_empty(existing, "province", province)
            if city is not None:
                self._fill_if_not_empty(existing, "city", city)
            if district is not None:
                self._fill_if_not_empty(existing, "district", district)
            if address is not None:
                self._fill_if_not_empty(existing, "address", address)
            if contacts_json is not None:
                existing_contacts = getattr(existing, "contacts") or ""
                merged = self._merge_contacts(existing_contacts, contacts_json)
                setattr(existing, "contacts", merged)
            setattr(existing, "is_manual", is_manual)
            setattr(existing, "is_sync", 1 if int(is_sync) == 1 else 0)
            self.session.commit()
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=cn,
                    aliases=aliases,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    contacts=contacts_json,
                    is_manual=is_manual,
                    is_sync=1 if int(is_sync) == 1 else 0,
                )
            )
            self.session.commit()
        return True

    @staticmethod
    def _parse_aliases_list(raw: str) -> list[str]:
        """将别名原始字符串解析为字符串列表.

        先尝试按 JSON 数组解析，失败时作为纯文本字符串处理。

        Args:
            raw: 原始别名字符串（可能是 JSON 数组或纯文本）

        Returns:
            去重去空的别名列表
        """
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
        s = raw.strip()
        return [s] if s else []

    @staticmethod
    def _fill_if_not_empty(instance, attr: str, value: str) -> None:
        """空优先填充：当前值为空时才写入新值.

        Args:
            instance: ORM 模型实例
            attr: 属性名
            value: 待写入的值
        """
        existing_value = (getattr(instance, attr) or "").strip()
        new_value = (value or "").strip()
        if not existing_value and new_value:
            setattr(instance, attr, new_value)

    @staticmethod
    def _parse_contacts(raw: str) -> list[dict]:
        """将联系人 JSON 字符串解析为字典列表.

        Args:
            raw: 联系人 JSON 数组字符串

        Returns:
            联系人字典列表，解析失败返回空列表
        """
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    @classmethod
    def _merge_contacts(cls, existing_json: str, new_json: str) -> str:
        """合并两组联系人 JSON 数组，按 contact_name 去重.

        先保留已有联系人，再追加新联系人中 contact_name 未重复的条目。

        Args:
            existing_json: 已有联系人 JSON 数组字符串
            new_json: 新增联系人 JSON 数组字符串

        Returns:
            合并去重后的联系人 JSON 数组字符串
        """
        existing = cls._parse_contacts(existing_json)
        new_contacts = cls._parse_contacts(new_json)
        seen_names: set[str] = set()
        merged: list[dict] = []
        for c in existing:
            name = (c.get("contact_name") or "").strip()
            if name and name not in seen_names:
                seen_names.add(name)
                merged.append(c)
        for c in new_contacts:
            name = (c.get("contact_name") or "").strip()
            if name and name not in seen_names:
                seen_names.add(name)
                merged.append(c)
        return json.dumps(merged, ensure_ascii=False)

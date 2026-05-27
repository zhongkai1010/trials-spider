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
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> List[Dict[str, Any]]:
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
        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", 1)
            self.session.commit()

    def build_alias_to_clean_name_map(self) -> Dict[str, str]:
        """构建 alias → clean_name 的映射表。

        遍历所有记录，将 aliases JSON 数组中的每一项
        映射到其 clean_name。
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
        existing_value = (getattr(instance, attr) or "").strip()
        new_value = (value or "").strip()
        if not existing_value and new_value:
            setattr(instance, attr, new_value)

    @staticmethod
    def _parse_contacts(raw: str) -> list[dict]:
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    @classmethod
    def _merge_contacts(cls, existing_json: str, new_json: str) -> str:
        existing = cls._parse_contacts(existing_json)
        new_contacts = cls._parse_contacts(new_json)
        seen_names: set[str] = set()
        merged: list[dict] = []
        # 先保留已有联系人，按 contact_name 去重
        for c in existing:
            name = (c.get("contact_name") or "").strip()
            if name and name not in seen_names:
                seen_names.add(name)
                merged.append(c)
        # 追加新联系人，跳过已存在的 contact_name
        for c in new_contacts:
            name = (c.get("contact_name") or "").strip()
            if name and name not in seen_names:
                seen_names.add(name)
                merged.append(c)
        return json.dumps(merged, ensure_ascii=False)

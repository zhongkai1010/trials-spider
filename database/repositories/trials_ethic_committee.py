"""trials_ethic_committee -- Repository

标准伦理委员会表按 (name, clean_name) upsert
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from common.json_utils import merge_aliases_cn_json
from database.models import TrialEthicCommittee
from database.repositories.base import BaseRepository

_ID_CHUNK_SIZE = 300


def _chunked_ids(ids: list[int], size: int = _ID_CHUNK_SIZE) -> list[list[int]]:
    """按 SQLite 参数限制切分 id 列表。"""
    return [ids[start : start + size] for start in range(0, len(ids), size)]


class TrialEthicCommitteeRepository(BaseRepository[TrialEthicCommittee]):
    model = TrialEthicCommittee

    def count_all_non_manual(self) -> int:
        """统计 is_manual=0 的记录总数.

        查询 trials_ethic_committee 表中 is_manual == 0 的记录数。

        Returns:
            非手动记录总数
        """
        return self.session.query(self.model).filter(self.model.is_manual == 0).count()

    def fetch_all_non_manual_range(
        self,
        offset: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """分页查询 is_manual=0 的记录.

        按 id 升序分页查询 is_manual=0 的记录。

        Args:
            offset: 偏移量（从 0 开始）
            limit: 每页条数

        Returns:
            字典列表，每条包含 id 和 clean_name 字段
        """
        rows = self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "clean_name": str(getattr(r, "clean_name") or ""),
            }
            for r in rows
        ]

    def fetch_all_non_manual_ids(self) -> list[int]:
        """查询 is_manual=0 的稳定候选 ID 列表。"""
        rows = self.session.query(self.model.id).filter(self.model.is_manual == 0).order_by(self.model.id).all()
        return [int(row[0]) for row in rows if row[0] is not None]

    def fetch_by_ids(self, ids: list[int]) -> list[dict[str, Any]]:
        """按 ID 列表查询标准伦理委员会记录。"""
        if not ids:
            return []
        rows = []
        for chunk in _chunked_ids(ids):
            rows.extend(
                self.session.query(self.model)
                .filter(self.model.id.in_(chunk))
                .order_by(self.model.id)
                .all()
            )
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "aliases": str(getattr(r, "aliases") or ""),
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
            self._finalize(commit=True)

    def batch_update_clean_name_and_set_manual(self, updates: list[dict[str, Any]]) -> int:
        """批量更新 clean_name 并标记 is_manual=1，单事务提交。"""
        rows = [
            {
                "id": int(row["id"]),
                "clean_name": str(row.get("clean_name") or ""),
                "is_manual": 1,
            }
            for row in updates
            if row.get("id")
        ]
        if not rows:
            return 0
        self.session.bulk_update_mappings(self.model, rows)
        self._finalize(commit=True)
        return len(rows)

    def apply_institution_matches_with_merge(self, matches: list[dict[str, Any]]) -> tuple[int, int, int]:
        """按机构匹配结果更新记录；目标 (name, clean_name) 冲突时合并 aliases 并删除冗余行。

        Args:
            matches: 匹配结果列表，每项含 record_id、目标机构字段及原始 name/aliases。

        Returns:
            (updated, merged_deleted, skipped) 主记录更新数、合并删除数、跳过数。
        """
        if not matches:
            return 0, 0, 0

        groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for match in matches:
            target_name = str(match.get("name") or "").strip()
            target_clean_name = str(match.get("clean_name") or "").strip()
            if not target_name:
                continue
            groups[(target_name, target_clean_name)].append(match)

        updated = 0
        merged_deleted = 0
        skipped = 0

        for (target_name, target_clean_name), items in groups.items():
            existing_main = self.get_or_none(name=target_name, clean_name=target_clean_name)
            candidate_ids = sorted(
                int(item["record_id"])
                for item in items
                if item.get("record_id")
            )
            if not candidate_ids:
                skipped += len(items)
                continue

            if existing_main is not None:
                main_id = int(existing_main.id)
                if main_id in candidate_ids:
                    duplicate_ids = [rid for rid in candidate_ids if rid != main_id]
                else:
                    duplicate_ids = candidate_ids[:]
            else:
                main_id = candidate_ids[0]
                duplicate_ids = candidate_ids[1:]

            main_entity = self.session.get(self.model, main_id)
            if main_entity is None:
                skipped += len(items)
                continue
            if int(getattr(main_entity, "is_manual") or 0) == 1:
                skipped += len(items)
                continue

            inst_fields = items[0]
            alias_items = self._collect_institution_merge_aliases(
                main_entity,
                duplicate_ids,
                target_name=target_name,
                target_clean_name=target_clean_name,
            )

            setattr(main_entity, "name", target_name)
            setattr(main_entity, "clean_name", target_clean_name)
            setattr(main_entity, "province", str(inst_fields.get("province") or ""))
            setattr(main_entity, "city", str(inst_fields.get("city") or ""))
            setattr(main_entity, "district", str(inst_fields.get("district") or ""))
            setattr(main_entity, "address", str(inst_fields.get("address") or ""))
            setattr(main_entity, "aliases", self._build_sorted_aliases_json(alias_items))

            for dup_id in duplicate_ids:
                dup_entity = self.session.get(self.model, dup_id)
                if dup_entity is None or int(dup_entity.id) == main_id:
                    continue
                self.session.delete(dup_entity)
                merged_deleted += 1

            updated += 1

        self._finalize(commit=True)
        return updated, merged_deleted, skipped

    def _collect_institution_merge_aliases(
        self,
        main_entity: TrialEthicCommittee,
        duplicate_ids: list[int],
        *,
        target_name: str,
        target_clean_name: str,
    ) -> list[str]:
        """收集主记录与冗余记录的别名来源。"""
        alias_items: list[str] = []
        alias_items.extend(self._parse_aliases_list(str(getattr(main_entity, "aliases") or "")))

        main_name = str(getattr(main_entity, "name") or "").strip()
        main_clean = str(getattr(main_entity, "clean_name") or "").strip()
        if main_name and main_name not in (target_name, target_clean_name):
            alias_items.append(main_name)
        if main_clean and main_clean not in (target_name, target_clean_name, main_name):
            alias_items.append(main_clean)

        for dup_id in duplicate_ids:
            dup_entity = self.session.get(self.model, dup_id)
            if dup_entity is None:
                continue
            dup_name = str(getattr(dup_entity, "name") or "").strip()
            dup_clean = str(getattr(dup_entity, "clean_name") or "").strip()
            if dup_name:
                alias_items.append(dup_name)
            if dup_clean and dup_clean not in (target_name, target_clean_name):
                alias_items.append(dup_clean)
            alias_items.extend(self._parse_aliases_list(str(getattr(dup_entity, "aliases") or "")))

        return alias_items

    @staticmethod
    def _build_sorted_aliases_json(alias_items: list[str]) -> str:
        """别名去重后按字典序排序并序列化为 JSON。"""
        seen: set[str] = set()
        normalized: list[str] = []
        for item in alias_items:
            text = (item or "").strip()
            if not text or text in seen:
                continue
            seen.add(text)
            normalized.append(text)
        return json.dumps(sorted(normalized), ensure_ascii=False)

    def build_alias_to_clean_name_map(self) -> dict[str, dict[str, Any]]:
        """构建 alias → 标准伦理委员会匹配信息映射.

        遍历所有标准伦理委员会记录，将 aliases JSON 数组中的每一项
        映射到其 clean_name 及 is_manual（同键保留首条）。

        Returns:
            key 为别名，value 含 ``clean_name``、``is_manual``
        """
        rows = self.session.query(self.model).all()
        mapping: dict[str, dict[str, Any]] = {}
        for r in rows:
            clean_name = str(getattr(r, "clean_name") or "").strip()
            if not clean_name:
                continue
            is_manual = int(getattr(r, "is_manual") or 0)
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
                    mapping[a] = {"clean_name": clean_name, "is_manual": is_manual}
        return mapping

    def upsert(
        self,
        name: str,
        clean_name: str,
        aliases: str | None = None,
        province: str | None = None,
        city: str | None = None,
        district: str | None = None,
        address: str | None = None,
        contacts_json: str | None = None,
        is_manual: int = 0,
    ) -> str:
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
            self._finalize(commit=True)
            return "updated"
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
                )
            )
            self._finalize(commit=True)
            return "inserted"

    def batch_upsert_standard(self, records: list[dict[str, Any]]) -> tuple[int, int]:
        """批量 upsert 标准伦理委员会记录，减少逐组 commit。"""
        written = 0
        skipped = 0
        for record in records:
            result = self._upsert_standard_in_session(record)
            if result == "skipped":
                skipped += 1
            else:
                written += 1
        if records:
            self._finalize(commit=True)
        return written, skipped

    def _upsert_standard_in_session(self, record: dict[str, Any]) -> str:
        """在当前事务中 upsert 单条标准伦理委员会记录。"""
        n = str(record.get("name") or "").strip()
        cn = str(record.get("clean_name") or "").strip()
        if not n:
            return "skipped"

        existing = self.get_or_none(name=n, clean_name=cn)
        aliases = record.get("aliases")
        province = record.get("province")
        city = record.get("city")
        district = record.get("district")
        address = record.get("address")
        contacts_json = record.get("contacts_json")
        is_manual = int(record.get("is_manual") or 0)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"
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
            return "updated"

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
            )
        )
        return "inserted"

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

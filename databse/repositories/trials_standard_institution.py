"""trials_standard_institution -- Repository

标准机构表 CRUD,alias 管理,平铺查询,去重合并

迁移自 ``apps/institution/database/trials_standard_institution.py``
及 ``apps/investigator/database/trials_standard_institution.py``

"""

import json
from typing import Any, Dict, List, Optional

from databse.models import TrialStandardInstitution
from databse.repositories.base import BaseRepository


class TrialsStandardInstitutionRepository(BaseRepository[TrialStandardInstitution]):
    model = TrialStandardInstitution

    def get_by_name(self, name: str) -> Optional[TrialStandardInstitution]:

        return self.get_or_none(name=name)

    def name_exists(self, *, name: str) -> bool:

        return self.exists(name=(name or "").strip())

    def upsert(
        self,
        *,
        name: str,
        clean_name: Optional[str] = None,
        aliases: Optional[str] = None,
        is_manual: int = 0,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        is_sync: int = 0,
    ) -> str:
        """按 (name, clean_name) upsert.

        is_manual=1 时 province/city/district/address 不被覆盖.

        Returns:
            inserted | updated | skipped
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
                setattr(existing, "aliases", aliases)

            if province is not None:
                setattr(existing, "province", province)

            if city is not None:
                setattr(existing, "city", city)

            if district is not None:
                setattr(existing, "district", district)

            if address is not None:
                setattr(existing, "address", address)

            self.session.commit()

            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=cn,
                    aliases=aliases,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    is_manual=1 if int(is_manual) == 1 else 0,
                    is_sync=1 if int(is_sync) == 1 else 0,
                )
            )

            self.session.commit()

            return "inserted"

    def get_by_name_full(self, *, name: str) -> Optional[Dict[str, Any]]:

        inst = self.get_or_none(name=(name or "").strip())
        if not inst:
            return None
        return {
            "id": inst.id,
            "name": inst.name,
            "is_manual": inst.is_manual,
            "province": inst.province,
            "city": inst.city,
            "district": inst.district,
            "address": inst.address,
        }

    def get_by_id_full(self, *, standard_id: int) -> Optional[Dict[str, Any]]:

        inst = self.session.get(self.model, standard_id)
        if not inst:
            return None
        return {
            "id": inst.id,
            "clean_name": inst.clean_name,
            "aliases": inst.aliases,
            "country": inst.country,
            "province": inst.province,
            "city": inst.city,
            "district": inst.district,
            "address": inst.address,
        }

    def get_by_alias(self, *, alias: str) -> Optional[Dict[str, Any]]:

        n = (alias or "").strip()
        if not n:
            return None
        inst = self.session.query(self.model).filter(self.model.aliases.like(f"%{n}%")).first()
        if not inst:
            return None
        return {
            "id": inst.id,
            "clean_name": inst.clean_name,
            "aliases": inst.aliases,
            "country": inst.country,
            "province": inst.province,
            "city": inst.city,
            "district": inst.district,
            "address": inst.address,
        }

    def find_address_by_clean_name(self, clean_name: str) -> Optional[Dict[str, Any]]:

        inst = self.get_or_none(clean_name=(clean_name or "").strip())
        if not inst:
            return None
        return {"province": inst.province, "city": inst.city, "district": inst.district}

    def get_aliases_by_id(self, *, standard_id: int) -> Optional[str]:

        inst = self.session.get(self.model, standard_id)
        if inst is None:
            return None
        raw = getattr(inst, "aliases")
        return str(raw) if raw is not None else None

    def update_aliases(
        self,
        *,
        standard_id: int,
        aliases_json: Optional[str],
        auto_commit: bool = True,
    ) -> None:
        """更新别名.

        Args:
            standard_id: 标准机构 id
            aliases_json: 别名 JSON 字符串
            auto_commit: 是否自动提交
        """
        inst = self.session.get(self.model, standard_id)
        if inst:
            setattr(inst, "aliases", aliases_json)

            if auto_commit:
                self.session.commit()

    def fetch_all(self) -> List[Dict[str, Any]]:
        """TBD."""
        rows = self.session.query(self.model).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "aliases": str(getattr(r, "aliases") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
            }
            for r in rows
        ]

    def fetch_all_clean_names(self) -> List[str]:
        """TBD."""
        pairs = self.fetch_all_names_with_region_and_id()
        seen: set[str] = set()
        result: list[str] = []
        for _, _, _, _, name in pairs:
            if name in seen:
                continue
            seen.add(name)
            result.append(name)
        return result

    def fetch_all_names_with_region_and_id(self) -> List[tuple[int, str, str, str, str]]:
        """TBD."""
        rows = self.session.query(self.model).all()
        seen: set[tuple[int, str, str, str, str]] = set()
        result: list[tuple[int, str, str, str, str]] = []

        for r in rows:
            sid = int(getattr(r, "id") or 0)
            province = str(getattr(r, "province") or "").strip()
            city = str(getattr(r, "city") or "").strip()
            district = str(getattr(r, "district") or "").strip()

            s = str(getattr(r, "clean_name") or "").strip()
            if s:
                key = (sid, province, city, district, s)
                if key not in seen:
                    seen.add(key)
                    result.append(key)

            aliases_raw = str(getattr(r, "aliases") or "").strip()
            if not aliases_raw:
                continue
            try:
                parsed = json.loads(aliases_raw)
            except Exception:
                continue
            if not isinstance(parsed, list):
                continue
            for a in parsed:
                if not isinstance(a, str):
                    continue
                aa = a.strip()
                if not aa:
                    continue
                key = (sid, province, city, district, aa)
                if key in seen:
                    continue
                seen.add(key)
                result.append(key)
        return result

    def fetch_all_for_cn_match(self) -> List[Dict[str, Any]]:
        """TBD."""
        rows = self.session.query(self.model).all()
        result: list[Dict[str, Any]] = []
        for r in rows:
            name = str(getattr(r, "name") or "").strip()
            clean_name = str(getattr(r, "clean_name") or "").strip()
            country = str(getattr(r, "country") or "").strip() or None
            province = str(getattr(r, "province") or "").strip() or None
            city = str(getattr(r, "city") or "").strip() or None
            district = str(getattr(r, "district") or "").strip() or None
            address = str(getattr(r, "address") or "").strip() or None

            aliases_list: list[str] = []
            aliases_raw = str(getattr(r, "aliases") or "").strip()
            if aliases_raw:
                try:
                    parsed = json.loads(aliases_raw)
                    if isinstance(parsed, list):
                        aliases_list = [str(a).strip() for a in parsed if isinstance(a, str)]
                except Exception:
                    pass

            for raw_clean_name in aliases_list:
                if not raw_clean_name:
                    continue
                result.append(
                    {
                        "name": name,
                        "clean_name": clean_name,
                        "raw_clean_name": raw_clean_name,
                        "country": country,
                        "province": province,
                        "city": city,
                        "district": district,
                        "address": address,
                    }
                )
        return result

    def fetch_by_id_map(self) -> Dict[int, Dict[str, Any]]:
        """TBD."""
        rows = self.fetch_all()
        return {r["id"]: r for r in rows if r.get("id")}

    def merge_duplicates_by_clean_name(self) -> Dict[str, int]:
        """按 clean_name 合并重复记录, 保留最早的一条, 其余删除.

        Returns:
            {"merged": 合并分组数, "deleted": 删除条数}
        """
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.clean_name.isnot(None),
                self.model.clean_name != "",
            )
            .order_by(self.model.clean_name, self.model.created_at.desc())
            .all()
        )

        groups: dict[str, list] = {}
        for r in rows:
            cn = str(getattr(r, "clean_name") or "").strip()
            if not cn:
                continue
            if cn not in groups:
                groups[cn] = []
            groups[cn].append(r)

        merged = 0
        deleted = 0
        for clean_name, group_rows in groups.items():
            if len(group_rows) < 2:
                continue
            main = group_rows[0]
            others = group_rows[1:]

            all_aliases: set[str] = set()
            for r in group_rows:
                raw_aliases = str(getattr(r, "aliases") or "")
                if raw_aliases:
                    try:
                        parsed = json.loads(raw_aliases)
                        if isinstance(parsed, list):
                            for a in parsed:
                                if isinstance(a, str) and a.strip():
                                    all_aliases.add(a.strip())
                    except Exception:
                        pass

            merged_json = json.dumps(sorted(all_aliases), ensure_ascii=False) if all_aliases else None
            setattr(main, "aliases", merged_json)
            merged += 1

            for r in others:
                self.session.delete(r)
                deleted += 1

        self.session.commit()
        return {"merged": merged, "deleted": deleted}

    def build_alias_to_clean_name_map(self) -> Dict[str, str]:
        """构建 alias → clean_name 的映射表。

        遍历所有 trials_standard_institution 记录，
        将 aliases JSON 数组中的每一项映射到其 clean_name。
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

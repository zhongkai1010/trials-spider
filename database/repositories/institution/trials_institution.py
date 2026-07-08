"""trials_institution -- Repository

标准机构表 CRUD,alias 管理,平铺查询,去重合并

迁移自 ``apps/institution/database/trials_standard_institution.py``
及 ``apps/investigator/database/trials_standard_institution.py``

"""

import json
from typing import Any, Optional

from database.models import TrialInstitution
from database.repositories.base import BaseRepository


class TrialInstitutionRepository(BaseRepository[TrialInstitution]):
    model = TrialInstitution

    def get_by_name(self, name: str) -> Optional[TrialInstitution]:
        """按机构名称查询标准机构。

        Args:
            name: 机构名称。

        Returns:
            匹配的标准机构实例，不存在时返回 ``None``。
        """
        return self.get_or_none(name=name)

    def name_exists(self, *, name: str) -> bool:
        """判断机构名称是否已存在。

        Args:
            name: 机构名称。

        Returns:
            True 表示已存在。
        """
        return self.exists(name=(name or "").strip())

    def upsert_record(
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
        registration_time: Optional[str] = None,
        registration_status: Optional[str] = None,
        source: Optional[str] = None,
        commit: bool = True,
    ) -> str:
        """按 (name, clean_name) upsert。

        is_manual=1 时 province/city/district/address 不被覆盖。

        Args:
            name: 机构名称。
            clean_name: 清洗后名称，为 None 时使用空字符串。
            aliases: 别名 JSON 字符串。
            is_manual: 是否手动录入，默认 0。
            country: 国家。
            province: 省。
            city: 市。
            district: 区。
            address: 地址。
            registration_time: 登记时间。
            registration_status: 登记状态。
            source: 数据来源。
            commit: 是否立即提交，默认 True。

        Returns:
            "inserted" | "updated" | "skipped"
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

            if registration_time is not None:
                setattr(existing, "registration_time", registration_time)

            if registration_status is not None:
                setattr(existing, "registration_status", registration_status)

            if source is not None:
                setattr(existing, "source", source)

            self._finalize(commit=commit)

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
                    registration_time=registration_time,
                    registration_status=registration_status,
                    source=source,
                    is_manual=1 if is_manual == 1 else 0,
                )
            )

            self._finalize(commit=commit)

            return "inserted"

    def get_by_name_full(self, *, name: str) -> Optional[dict[str, Any]]:
        """按名称查询机构完整信息。

        Args:
            name: 机构名称。

        Returns:
            机构信息字典，不存在时返回 ``None``。
        """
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

    def get_by_id_full(self, *, standard_id: int) -> Optional[dict[str, Any]]:
        """按 id 查询机构完整信息。

        Args:
            standard_id: 标准机构 id。

        Returns:
            机构信息字典，不存在时返回 ``None``。
        """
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

    def get_by_alias(self, *, alias: str) -> Optional[dict[str, Any]]:
        """按别名模糊查询机构。

        Args:
            alias: 别名关键词。

        Returns:
            机构信息字典，不存在时返回 ``None``。
        """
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

    def find_address_by_clean_name(self, clean_name: str) -> Optional[dict[str, Any]]:
        """按 clean_name 查询省/市/区。

        Args:
            clean_name: 清洗后名称。

        Returns:
            含 province、city、district 的字典，不存在时返回 ``None``。
        """
        inst = self.get_or_none(clean_name=(clean_name or "").strip())
        if not inst:
            return None
        return {"province": inst.province, "city": inst.city, "district": inst.district}

    def get_aliases_by_id(self, *, standard_id: int) -> Optional[str]:
        """按 id 查询别名 JSON。

        Args:
            standard_id: 标准机构 id。

        Returns:
            别名 JSON 字符串，不存在时返回 ``None``。
        """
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
        """更新别名。

        Args:
            standard_id: 标准机构 id。
            aliases_json: 别名 JSON 字符串。
            auto_commit: 是否自动提交。
        """
        inst = self.session.get(self.model, standard_id)
        if inst:
            setattr(inst, "aliases", aliases_json)

            if auto_commit:
                self._finalize(commit=True)

    def update_aliases_by_uid(
        self,
        *,
        standard_uid: str,
        aliases_json: Optional[str],
        auto_commit: bool = True,
    ) -> None:
        """按 uid 更新别名。

        Args:
            standard_uid: 标准机构 uid。
            aliases_json: 别名 JSON 字符串。
            auto_commit: 是否自动提交。
        """
        uid = (standard_uid or "").strip()
        if not uid:
            return
        inst = self.session.query(self.model).filter(self.model.uid == uid).first()
        if inst:
            setattr(inst, "aliases", aliases_json)

            if auto_commit:
                self._finalize(commit=True)

    def fetch_all(self) -> list[dict[str, Any]]:
        """拉取全部记录。

        Returns:
            字典列表，每项含 id/uid/name/clean_name/aliases/地区/address/is_manual。
        """
        rows = self.session.query(self.model).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "uid": str(getattr(r, "uid") or "").strip(),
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

    def fetch_all_similarity_candidates(self) -> list[dict[str, Any]]:
        """拉取相似度候选所需的标准机构完整字段。

        Returns:
            字典列表，每项含 uid/name/clean_name/aliases/地区/address/is_manual。
        """
        return self.fetch_all()

    def fetch_all_clean_names(self) -> list[str]:
        """拉取去重后的 clean_name 列表。

        Returns:
            去重的 clean_name 字符串列表。
        """
        pairs = self.fetch_all_names_with_region_and_uid()
        seen: set[str] = set()
        result: list[str] = []
        for _, _, _, _, name, _ in pairs:
            if name in seen:
                continue
            seen.add(name)
            result.append(name)
        return result

    def fetch_all_names_with_region_and_uid(self) -> list[tuple[str, str, str, str, str, str]]:
        """拉取所有名称（含别名展开）并附带地区、uid 与标准机构 name。

        Returns:
            (uid, province, city, district, match_name, institution_name) 元组列表。
        """
        rows = self.session.query(self.model).all()
        seen: set[tuple[str, str, str, str, str, str]] = set()
        result: list[tuple[str, str, str, str, str, str]] = []

        for r in rows:
            uid = str(getattr(r, "uid") or "").strip()
            if not uid:
                continue
            institution_name = str(getattr(r, "name") or "").strip()
            if not institution_name:
                continue
            province = str(getattr(r, "province") or "").strip()
            city = str(getattr(r, "city") or "").strip()
            district = str(getattr(r, "district") or "").strip()

            s = str(getattr(r, "clean_name") or "").strip()
            if s:
                key = (uid, province, city, district, s, institution_name)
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
                key = (uid, province, city, district, aa, institution_name)
                if key in seen:
                    continue
                seen.add(key)
                result.append(key)
        return result

    def fetch_all_for_cn_match(self) -> list[dict[str, Any]]:
        """拉取用于中文匹配的全部记录（含别名展开）。

        Returns:
            字典列表，每项含 name/clean_name/raw_clean_name/地区/address。
        """
        rows = self.session.query(self.model).all()
        result: list[dict[str, Any]] = []
        for r in rows:
            uid = str(getattr(r, "uid") or "").strip()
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
                        aliases_list = [a.strip() for a in parsed if isinstance(a, str)]
                except Exception:
                    pass

            for raw_clean_name in aliases_list:
                if not raw_clean_name:
                    continue
                result.append(
                    {
                        "uid": uid,
                        "name": name,
                        "clean_name": clean_name,
                        "raw_clean_name": raw_clean_name,
                        "country": country,
                        "province": province,
                        "city": city,
                        "district": district,
                        "address": address,
                        "is_manual": int(getattr(r, "is_manual") or 0),
                    }
                )
        return result

    def fetch_by_name_map(self) -> dict[str, dict[str, Any]]:
        """拉取全部记录并以 ``trials_institution.name`` 为键构建映射。

        Returns:
            {name: 记录字典} 映射。
        """
        rows = self.fetch_all()
        result: dict[str, dict[str, Any]] = {}
        for r in rows:
            name = str(r.get("name") or "").strip()
            if name:
                result[name] = r
        return result

    def fetch_by_uid_map(self) -> dict[str, dict[str, Any]]:
        """拉取全部记录并以 uid 为键构建映射。

        Returns:
            {uid: 记录字典} 映射。
        """
        rows = self.fetch_all()
        return {r["uid"]: r for r in rows if r.get("uid")}

    def merge_duplicates_by_clean_name(self) -> dict[str, int]:
        """按 clean_name 合并重复记录，保留最早的一条，其余删除。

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

        self._finalize(commit=True)
        return {"merged": merged, "deleted": deleted}

    def build_alias_to_clean_name_map(self) -> dict[str, str]:
        """构建 alias → clean_name 的映射表。

        遍历所有 trials_institution 记录，
        将 aliases JSON 数组中的每一项映射到其 clean_name。

        Returns:
            {alias: clean_name} 映射字典。
        """
        rows = self.session.query(self.model).all()
        mapping: dict[str, str] = {}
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

    def build_match_index(self) -> dict[str, dict[str, Any]]:
        """构建机构匹配索引。

        将 clean_name 及 aliases 中的每一项作为 key，
        映射到 name/clean_name/省市区地址等标准字段。
        同一 key 以首次写入为准。

        Returns:
            {lookup_key: 机构标准字段字典} 映射。
        """
        rows = self.session.query(self.model).all()
        mapping: dict[str, dict[str, Any]] = {}

        def _add_key(key: str, record: dict[str, Any]) -> None:
            if key and key not in mapping:
                mapping[key] = record

        for r in rows:
            record = {
                "name": str(getattr(r, "name") or "").strip(),
                "clean_name": str(getattr(r, "clean_name") or "").strip(),
                "province": str(getattr(r, "province") or "").strip(),
                "city": str(getattr(r, "city") or "").strip(),
                "district": str(getattr(r, "district") or "").strip(),
                "address": str(getattr(r, "address") or "").strip(),
            }
            clean_name = record["clean_name"]
            if clean_name:
                _add_key(clean_name, record)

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
                _add_key(alias.strip(), record)
        return mapping

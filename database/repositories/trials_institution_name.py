"""trials_institution_name -- Repository

机构名称汇总表 CRUD,查询,统计与 upsert

迁移自 ``apps/institution/database/trials_institution_name.py``
及 ``apps/investigator/database/trials_institution_name.py``

"""

from typing import Any, Optional

from database.models import TrialInstitutionName
from database.repositories.base import BaseRepository


class TrialsInstitutionNameRepository(BaseRepository[TrialInstitutionName]):
    model = TrialInstitutionName

    def list_by_category(self, category: str, limit: int = -1) -> list[TrialInstitutionName]:

        return self.list_by(category=category, limit=limit if limit > 0 else 10000)

    def list_by_source(self, source: str, limit: int = -1) -> list[TrialInstitutionName]:

        return self.list_by(source=source, limit=limit if limit > 0 else 10000)

    def count_all_names(self) -> int:
        """统计记录总数."""
        return self.count_all()

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 与 is_manual 统计候选记录数."""
        return self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).count()

    def count_pending_normalize(self) -> int:
        """统计待规范化的记录数（clean_name 为空且非手动录入）。

        Returns:
            待规范化记录总数。
        """
        return self.session.query(self.model).filter(self.model.clean_name == "", self.model.is_manual == 0).count()

    def fetch_all_names_range(self, offset: int, limit: int) -> list[dict[str, Any]]:

        rows = self.session.query(self.model).filter(self.model.is_manual == 0).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

    def fetch_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> list[dict[str, Any]]:
        """按条件分页查询候选记录.

        Args:
            offset: 偏移量
            limit: 限制条数
            category: 分类
            is_manual: 是否人工标记

        Returns:
            记录列表
        """
        rows = self.session.query(self.model).filter(self.model.category == category, self.model.is_manual == is_manual).order_by(self.model.id).offset(offset).limit(limit).all()

        return [
            {
                "id": int(getattr(r, "id") or 0),
                "name": str(getattr(r, "name") or ""),
                "clean_name": str(getattr(r, "clean_name") or ""),
                "category": str(getattr(r, "category") or ""),
                "country": str(getattr(r, "country") or ""),
                "province": str(getattr(r, "province") or ""),
                "city": str(getattr(r, "city") or ""),
                "district": str(getattr(r, "district") or ""),
                "address": str(getattr(r, "address") or ""),
                "source": str(getattr(r, "source") or ""),
                "third_party_id": str(getattr(r, "third_party_id") or ""),
                "is_manual": int(getattr(r, "is_manual") or 0),
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

    def fetch_grouped_clean_names(
        self,
        *,
        category: str,
        is_manual: int,
        min_count: int = 0,
    ) -> list[dict[str, Any]]:
        """按 clean_name 分组查询记录列表.

        Args:
            category: 分类
            is_manual: 是否人工标记
            min_count: 分组最小条数

        Returns:
            每个分组含 clean_name 和 count
        """
        from sqlalchemy import func

        rows = (
            self.session.query(self.model.clean_name, func.count(self.model.id).label("count"))
            .filter(
                self.model.category == category,
                self.model.is_manual == is_manual,
                func.trim(func.coalesce(self.model.clean_name, "")).isnot(None),
                func.trim(func.coalesce(self.model.clean_name, "")) != "",
                self.model.source == "cde_trial",
            )
            .group_by(self.model.clean_name)
            .having(func.count(self.model.id) >= min_count)
            .order_by(func.count(self.model.id).desc(), self.model.clean_name)
            .all()
        )

        return [{"clean_name": r[0], "count": r[1]} for r in rows if r[0]]

    def find_payload_by_name(self, *, name: str) -> Optional[dict[str, Optional[str]]]:

        inst = self.get_or_none(name=(name or "").strip())
        if not inst:
            return None
        return {
            "institution_clean_name": str(getattr(inst, "clean_name") or "") or None,
            "country": str(getattr(inst, "country") or "") or None,
            "province": str(getattr(inst, "province") or "") or None,
            "city": str(getattr(inst, "city") or "") or None,
            "district": str(getattr(inst, "district") or "") or None,
            "address": str(getattr(inst, "address") or "") or None,
        }

    def update_location_fields(
        self,
        *,
        record_id: int,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        only_when_not_manual: bool = True,
    ) -> int:
        """回写 country/province/city/district."""
        inst = self.session.get(self.model, record_id)
        if not inst:
            return 0
        if only_when_not_manual and int(getattr(inst, "is_manual") or 0):
            return 0
        if country is not None:
            setattr(inst, "country", country)
        if province is not None:
            setattr(inst, "province", province)
        if city is not None:
            setattr(inst, "city", city)
        if district is not None:
            setattr(inst, "district", district)
        self._finalize(commit=True)
        return 1

    def update_name_clean_name(self, record_id: int, clean_name: str) -> None:

        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            self._finalize(commit=True)

    def update_name_category(self, record_id: int, category: str) -> None:

        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "category", category)
            self._finalize(commit=True)

    def update_name_clean_name_and_manual(self, record_id: int, clean_name: str, is_manual: int = 1) -> None:

        inst = self.session.get(self.model, record_id)
        if inst:
            setattr(inst, "clean_name", clean_name)
            setattr(inst, "is_manual", is_manual)
            self._finalize(commit=True)

    def update_name_location_and_manual(
        self,
        record_id: int,
        *,
        clean_name: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        is_manual: int = 1,
    ) -> None:
        """按 id 更新 clean_name + 位置信息,并置 is_manual."""
        inst = self.session.get(self.model, record_id)
        if not inst:
            return
        if clean_name is not None:
            setattr(inst, "clean_name", clean_name)
        if country is not None:
            setattr(inst, "country", country)
        if province is not None:
            setattr(inst, "province", province)
        if city is not None:
            setattr(inst, "city", city)
        if district is not None:
            setattr(inst, "district", district)
        if address is not None:
            setattr(inst, "address", address)
        setattr(inst, "is_manual", is_manual)
        self._finalize(commit=True)

    def bulk_update_by_clean_name(
        self,
        *,
        old_clean_name: str,
        new_clean_name: str,
        country: Optional[str],
        province: Optional[str],
        city: Optional[str],
        district: Optional[str],
        address: Optional[str],
        is_manual: int = 1,
    ) -> int:
        """按 old_clean_name 批量更新."""
        o = (old_clean_name or "").strip()
        n = (new_clean_name or "").strip()
        if not o or not n:
            return 0
        rows = (
            self.session.query(self.model)
            .filter(
                self.model.clean_name == o,
                self.model.is_manual == 0,
                self.model.category == "cn_pure",
            )
            .all()
        )
        count = 0
        for inst in rows:
            setattr(inst, "clean_name", n)
            if country is not None:
                setattr(inst, "country", country)
            if province is not None:
                setattr(inst, "province", province)
            if city is not None:
                setattr(inst, "city", city)
            if district is not None:
                setattr(inst, "district", district)
            if address is not None:
                setattr(inst, "address", address)
            setattr(inst, "is_manual", is_manual)
            count += 1
        self._finalize(commit=True)
        return count

    def update_names_by_clean_name_to_standard(
        self,
        *,
        old_clean_name: str,
        new_clean_name: str,
        country: Optional[str],
        province: Optional[str],
        city: Optional[str],
        district: Optional[str],
        address: Optional[str],
        is_manual: int = 1,
        auto_commit: bool = True,
    ) -> int:
        """把某个 clean_name 的记录同步到标准机构字段."""
        return self.bulk_update_by_clean_name(
            old_clean_name=old_clean_name,
            new_clean_name=new_clean_name,
            country=country,
            province=province,
            city=city,
            district=district,
            address=address,
            is_manual=is_manual,
        )

    def upsert(
        self,
        name: str,
        source: str,
        third_party_id: str,
        clean_name: Optional[str] = None,
        category: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        is_manual: int = 0,
        commit: bool = True,
    ) -> str:
        """按 (name, third_party_id, source) upsert.

        is_manual=1 的已有记录不会自动覆盖.

        Returns:
            "inserted" 表示新增记录，"updated" 表示更新已有记录，
            "skipped" 表示 name 为空或遇到 is_manual=1 的记录
        """
        n = (name or "").strip()
        if not n:
            return "skipped"
        existing = self.get_or_none(name=n, third_party_id=third_party_id, source=source)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"  # 不覆盖手动维护的记录

            if clean_name is not None:
                setattr(existing, "clean_name", clean_name)

            if category is not None:
                setattr(existing, "category", category)

            if country is not None:
                setattr(existing, "country", country)

            if province is not None:
                setattr(existing, "province", province)

            if city is not None:
                setattr(existing, "city", city)

            if district is not None:
                setattr(existing, "district", district)

            if address is not None:
                setattr(existing, "address", address)
            setattr(existing, "is_manual", is_manual)

            self._finalize(commit=commit)
            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    category=category,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    source=source,
                    third_party_id=third_party_id,
                    is_manual=is_manual,
                )
            )

            self._finalize(commit=commit)
            return "inserted"

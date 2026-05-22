"""trials_investigator_names -- Repository

研究者名称汇总表 CRUD,查询,统计与 upsert

迁移自 ``apps/investigator/database/trials_investigator_names.py``

"""

from typing import Any, Dict, List, Optional

from databse.models import TrialInvestigatorName
from databse.repositories.base import BaseRepository


class TrialsInvestigatorNamesRepository(BaseRepository[TrialInvestigatorName]):
    model = TrialInvestigatorName

    def list_by_name(self, name: str, limit: int = 100) -> List[TrialInvestigatorName]:

        return self.list_by(name=name, limit=limit)

    def count_all_names(self) -> int:
        """统计记录总数."""
        return self.count_all()

    def count_by_category(self, *, category: str) -> int:
        """按 category 统计记录数（不区分 is_manual）。"""
        return self.session.query(self.model).filter(self.model.category == category).count()

    def count_candidates(self, *, category: str, is_manual: int = 0) -> int:
        """按 category 与 is_manual 统计候选记录数."""
        return (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .count()
        )

    def fetch_candidates_range(
        self,
        offset: int,
        limit: int,
        *,
        category: str,
        is_manual: int = 0,
    ) -> List[Dict[str, Any]]:
        """按条件分页查询候选记录."""
        rows = (
            self.session.query(self.model)
            .filter(self.model.category == category, self.model.is_manual == is_manual)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [{c.key: getattr(r, c.key) for c in self.model.__table__.columns} for r in rows]

    def upsert(
        self,
        *,
        name: str,
        source: str,
        third_party_id: str,
        institution_name: Optional[str] = None,
        clean_name: Optional[str] = None,
        institution_clean_name: Optional[str] = None,
        degree: Optional[str] = None,
        title: Optional[str] = None,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        specialty_name: Optional[str] = None,
        category: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        is_manual: int = 0,
        is_sync: int = 0,
    ) -> str:
        """按 (name, institution_name, source, third_party_id) upsert.

        Returns:
            inserted | updated | skipped
        """
        n = (name or "").strip()
        src = (source or "").strip()
        third_id = (third_party_id or "").strip()
        ins = (institution_name or "").strip()
        if not n or not src or not third_id:
            return "skipped"

        existing = self.get_or_none(name=n, institution_name=ins, source=src, third_party_id=third_id)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"

            for k, v in [
                ("clean_name", clean_name),
                ("institution_clean_name", institution_clean_name),
                ("degree", degree),
                ("title", title),
                ("phone", phone),
                ("email", email),
                ("specialty_name", specialty_name),
                ("category", category),
                ("country", country),
                ("province", province),
                ("city", city),
                ("district", district),
                ("address", address),
            ]:
                if v is not None:
                    setattr(existing, k, v)
            setattr(existing, "is_manual", 1 if int(is_manual) == 1 else 0)
            setattr(existing, "is_sync", 1 if int(is_sync) == 1 else 0)

            self.session.commit()

            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    institution_name=ins,
                    institution_clean_name=institution_clean_name,
                    degree=degree,
                    title=title,
                    phone=phone,
                    email=email,
                    specialty_name=specialty_name,
                    category=category,
                    source=src,
                    third_party_id=third_id,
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

    def fetch_range(self, *, offset: int, limit: int) -> List[Dict[str, Any]]:

        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "institution_name": r.institution_name,
                "institution_clean_name": r.institution_clean_name,
                "country": r.country,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "address": r.address,
                "is_manual": r.is_manual,
            }
            for r in rows
        ]

    def fetch_for_classify_range(self, *, offset: int, limit: int) -> List[Dict[str, Any]]:

        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {"id": r.id, "clean_name": r.clean_name, "category": r.category, "is_manual": r.is_manual} for r in rows
        ]

    def fetch_for_cn_match_range(self, *, offset: int, limit: int) -> List[Dict[str, Any]]:

        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "clean_name": r.clean_name,
                "institution_clean_name": r.institution_clean_name,
                "is_manual": r.is_manual,
            }
            for r in rows
        ]

    def fetch_all_by_category(self, *, category: str) -> List[Dict[str, Any]]:

        rows = self.session.query(self.model).filter(self.model.category == category).order_by(self.model.id).all()
        return [{c.key: getattr(r, c.key) for c in self.model.__table__.columns} for r in rows]

    def update_institution_by_id(
        self,
        *,
        row_id: int,
        institution_clean_name: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
    ) -> bool:
        """按主键更新机构与区划字段(仅 is_manual=0)."""
        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if int(getattr(inst, "is_manual") or 0):
            return False
        if institution_clean_name is not None:
            setattr(inst, "institution_clean_name", institution_clean_name)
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
        self.session.commit()
        return True

    def update_category_by_id(self, *, row_id: int, category: Optional[str]) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if category is not None:
            setattr(inst, "category", category)
        self.session.commit()
        return True

    def update_is_manual_by_id(self, *, row_id: int, is_manual: int) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        setattr(inst, "is_manual", is_manual)
        self.session.commit()
        return True

    def update_clean_name_by_id(self, *, row_id: int, clean_name: Optional[str]) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if clean_name is not None:
            setattr(inst, "clean_name", clean_name)
        self.session.commit()
        return True

    def delete_by_id(self, *, row_id: int) -> bool:

        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        self.session.delete(inst)
        self.session.commit()
        return True

    def update_clean_name_by_category(self, *, category: str, clean_name: Optional[str]) -> int:

        if clean_name is None:
            return 0
        count = (
            self.session.query(self.model).filter(self.model.category == category).update({"clean_name": clean_name})
        )
        self.session.commit()
        return count

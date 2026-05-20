"""trials_standard_investigators -- Repository

标准研究者表 CRUD,查询,机构名称同步

迁移自 ``apps/investigator/database/trials_standard_investigators.py``

"""

from typing import Any, Dict, List, Optional

from databse.models import TrialStandardInvestigator
from databse.repositories.base import BaseRepository


class TrialsStandardInvestigatorsRepository(BaseRepository[TrialStandardInvestigator]):
    model = TrialStandardInvestigator

    def get_by_name(self, name: str) -> Optional[TrialStandardInvestigator]:

        return self.get_or_none(name=name)

    def exists_by_name_and_institution(self, *, name: str, institution_name: str) -> bool:

        return self.exists(
            name=(name or "").strip(),
            institution_name=(institution_name or "").strip(),
        )

    def upsert(
        self,
        *,
        name: str,
        institution_name: str,
        clean_name: Optional[str] = None,
        institution_clean_name: Optional[str] = None,
        specialty_name: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
        is_manual: int = 0,
        is_sync: int = 0,
    ) -> str:
        """按 (name, institution_name) upsert.

        is_manual=1 时不被覆盖.

        Returns:
            inserted | updated | skipped
        """
        n = (name or "").strip()
        ins = (institution_name or "").strip()
        if not n:
            return "skipped"

        existing = self.get_or_none(name=n, institution_name=ins)

        if existing:
            if int(getattr(existing, "is_manual") or 0):
                return "skipped"

            if clean_name is not None:
                setattr(existing, "clean_name", clean_name)

            if institution_clean_name is not None:
                setattr(existing, "institution_clean_name", institution_clean_name)

            if specialty_name is not None:
                setattr(existing, "specialty_name", specialty_name)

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

            self.session.commit()

            return "updated"
        else:
            self.session.add(
                self.model(
                    name=n,
                    clean_name=clean_name,
                    institution_name=ins,
                    institution_clean_name=institution_clean_name,
                    specialty_name=specialty_name,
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

    def count_all_for_institution_name_sync(self) -> int:
        """统计待同步机构名称的记录数."""
        return self.count_all()

    def fetch_all_for_institution_name_sync(self) -> List[Dict[str, Any]]:
        """TBD."""
        rows = self.session.query(self.model).order_by(self.model.id).all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "clean_name": r.clean_name,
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

    def update_institution_by_id(
        self,
        *,
        row_id: int,
        clean_name: Optional[str] = None,
        institution_clean_name: Optional[str] = None,
        country: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        address: Optional[str] = None,
    ) -> bool:
        """按主键更新机构相关字段(仅 is_manual=0)."""
        inst = self.session.get(self.model, row_id)
        if not inst:
            return False
        if int(getattr(inst, "is_manual") or 0):
            return False
        if clean_name is not None:
            setattr(inst, "clean_name", clean_name)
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

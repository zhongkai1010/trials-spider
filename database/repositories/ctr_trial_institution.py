"""ctr_trial_institution -- Repository

ChiCTR 参与机构表插入按 (registration_number, institution_name) 唯一

迁移自 ``apps/chictr/database/trials_institutions.py``

"""

from typing import Any

from database.models import CTRTrialInstitution
from database.repositories.base import BaseRepository


class CTRTrialInstitutionRepository(BaseRepository[CTRTrialInstitution]):
    model = CTRTrialInstitution

    def list_by_registration_number(self, reg: str) -> list[CTRTrialInstitution]:
        """按登记号查询试验机构列表。"""
        return self.list_by(registration_number=reg, limit=-1)

    def exists_by_keys(self, registration_number: str, institution_name: str) -> bool:
        """按关键字段判断试验机构是否存在。"""
        return self.exists(registration_number=registration_number, institution_name=institution_name)

    def insert(
        self,
        registration_number: str,
        institution_name: str,
        organization_level: str = "",
        country: str = "",
        province: str = "",
        city: str = "",
        district: str = "",
        address: str = "",
        is_lead_unit: int = 0,
    ) -> bool:
        """插入一条参与机构记录.已存在则忽略.

        Returns:
            True=已插入 False=已存在
        """
        if not registration_number or not institution_name:
            return False

        if self.exists_by_keys(registration_number, institution_name):
            return False

        self.session.add(
            self.model(
                registration_number=registration_number,
                institution_name=institution_name,
                organization_level=organization_level or "",
                country=country or "",
                province=province or "",
                city=city or "",
                district=district or "",
                address=address or "",
                is_lead_unit=is_lead_unit,
            )
        )

        self._finalize(commit=True)

        return True

    def count_all(self) -> int:
        """统计 ctr_trial_institution 总记录数."""
        return super().count_all()

    def fetch_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页查询参与机构记录."""
        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "organization_level": r.organization_level,
                "country": r.country,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "address": r.address,
                "is_lead_unit": r.is_lead_unit,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

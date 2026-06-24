"""ctr_trial_institution -- Repository

ChiCTR 参与机构表插入按 (registration_number, institution_name) 唯一

迁移自 ``apps/chictr/database/trials_institutions.py``

"""

from typing import Any

from sqlalchemy import func

from database.models import CTRTrialInstitution
from database.repositories.base import BaseRepository


class CTRTrialInstitutionRepository(BaseRepository[CTRTrialInstitution]):
    model = CTRTrialInstitution

    def get_all_id_bounds(self) -> tuple[int, int] | None:
        """获取全部记录的最小和最大 id."""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_all_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内的真实记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def fetch_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[CTRTrialInstitution]:
        """按 id keyset 窗口读取 ORM 记录."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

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

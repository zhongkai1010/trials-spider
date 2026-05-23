"""cde_trials_institutions -- Repository

参与机构明细按 (registration_number, institution_name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trials_institutions.py``

"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import case, func

from databse.models import CDETrialInstitution
from databse.repositories.base import BaseRepository


class CDETrialsInstitutionsRepository(BaseRepository[CDETrialInstitution]):
    model = CDETrialInstitution

    def list_by_registration_number(self, reg: str) -> List[CDETrialInstitution]:

        return self.list_by(registration_number=reg, limit=-1)

    def count_centers_by_registration_number(self, reg: str) -> Tuple[int, int, int]:
        """统计指定登记号的参与中心数（总数、国内、国外）."""
        rn = (reg or "").strip()
        if not rn:
            return 0, 0, 0
        m = self.model
        total, domestic, foreign = (
            self.session.query(
                func.count(),
                func.sum(case((m.country_or_region == "中国", 1), else_=0)),
                func.sum(case((m.country_or_region != "中国", 1), else_=0)),
            )
            .filter(m.registration_number == rn)
            .one()
        )
        return (
            int(total or 0),
            int(domestic or 0),
            int(foreign or 0),
        )

    def upsert(
        self,
        registration_number: str,
        institution_name: str,
        is_lead_unit: int,
        country_or_region: Optional[str] = None,
        province: Optional[str] = None,
        city: Optional[str] = None,
        postal_address: Optional[str] = None,
        *,
        commit: bool = True,
    ) -> None:
        """按 ``(registration_number, institution_name)`` upsert.

        更新时 is_lead_unit 任一为 1 则保持 1;地址字段有值优先保留.

        Args:
            registration_number: 登记号.
            institution_name: 机构名称.
            is_lead_unit: 是否组长单位(0/1).
            country_or_region: 国家或地区.
            province: 省(州).
            city: 市.
            postal_address: 通讯地址.
            commit: 是否自动提交,默认 ``True``.
        """
        rn = (registration_number or "").strip()
        name = (institution_name or "").strip()
        if not rn or not name:
            return

        existing = self.get_or_none(registration_number=rn, institution_name=name)

        if existing:
            new_lead = 1 if (int(getattr(existing, "is_lead_unit", 0)) == 1 or is_lead_unit == 1) else 0
            setattr(existing, "is_lead_unit", new_lead)

            if country_or_region:
                setattr(existing, "country_or_region", country_or_region)

            if province:
                setattr(existing, "province", province)

            if city:
                setattr(existing, "city", city)

            if postal_address:
                setattr(existing, "postal_address", postal_address)

            setattr(existing, "updated_at", func.current_timestamp())

            if commit:
                self.session.commit()
        else:
            data = dict(
                registration_number=rn,
                institution_name=name,
                is_lead_unit=1 if is_lead_unit == 1 else 0,
                country_or_region=country_or_region,
                province=province,
                city=city,
                postal_address=postal_address,
            )

            self.session.add(self.model(**data))

            if commit:
                self.session.commit()

    def count_all(self) -> int:
        return super().count_all()

    def fetch_range(self, offset: int, limit: int) -> List[Dict[str, Any]]:
        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "country_or_region": r.country_or_region,
                "province": r.province,
                "city": r.city,
                "postal_address": r.postal_address,
                "is_lead_unit": r.is_lead_unit,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

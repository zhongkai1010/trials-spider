"""cde_trial_institution -- Repository

参与机构明细按 (registration_number, institution_name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_institution.py``

"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func

from database.models import CDETrialInstitution
from database.repositories.base import BaseRepository


class CDETrialInstitutionRepository(BaseRepository[CDETrialInstitution]):
    model = CDETrialInstitution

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
    ) -> list[CDETrialInstitution]:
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

    def list_by_registration_number(self, reg: str) -> list[CDETrialInstitution]:

        return self.list_by(registration_number=reg, limit=-1)

    def count_centers_by_registration_number(self, reg: str) -> tuple[int, int, int]:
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

    def count_centers_by_registration_numbers(self, regs: list[str]) -> dict[str, tuple[int, int, int]]:
        """批量统计多个登记号的参与中心数（总数、国内、国外）。"""
        registration_numbers = [reg.strip() for reg in regs if (reg or "").strip()]
        if not registration_numbers:
            return {}
        m = self.model
        rows = (
            self.session.query(
                m.registration_number,
                func.count(),
                func.sum(case((m.country_or_region == "中国", 1), else_=0)),
                func.sum(case((m.country_or_region != "中国", 1), else_=0)),
            )
            .filter(m.registration_number.in_(registration_numbers))
            .group_by(m.registration_number)
            .all()
        )
        return {
            str(reg): (
                int(total or 0),
                int(domestic or 0),
                int(foreign or 0),
            )
            for reg, total, domestic, foreign in rows
        }

    def upsert_record(
        self,
        registration_number: str,
        institution_name: str,
        is_lead_unit: int,
        country_or_region: str | None = None,
        province: str | None = None,
        city: str | None = None,
        postal_address: str | None = None,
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
                self._finalize(commit=True)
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
                self._finalize(commit=True)

    def count_all(self) -> int:
        """统计全部记录数。"""
        return super().count_all()

    def fetch_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页查询试验机构记录。"""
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

"""cde_trial_investigator -- Repository

研究者明细按 (registration_number, institution_name, name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_investigator.py``

"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func

from database.models import CDETrialInvestigator
from database.repositories.base import BaseRepository


class CDETrialInvestigatorRepository(BaseRepository[CDETrialInvestigator]):
    model = CDETrialInvestigator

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
    ) -> list[CDETrialInvestigator]:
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

    def list_by_registration_number(self, reg: str) -> list[CDETrialInvestigator]:

        return self.list_by(registration_number=reg, limit=-1)

    def count_principal_by_registration_number(self, reg: str) -> int:
        """统计指定登记号的主要研究者人数."""
        rn = (reg or "").strip()
        if not rn:
            return 0
        return self.count(registration_number=rn, is_principal_investigator=1)

    def count_principal_by_registration_numbers(self, regs: list[str]) -> dict[str, int]:
        """批量统计多个登记号的主要研究者人数。"""
        registration_numbers = [reg.strip() for reg in regs if (reg or "").strip()]
        if not registration_numbers:
            return {}
        rows = (
            self.session.query(self.model.registration_number, func.count())
            .filter(
                self.model.registration_number.in_(registration_numbers),
                self.model.is_principal_investigator == 1,
            )
            .group_by(self.model.registration_number)
            .all()
        )
        return {str(reg): int(count or 0) for reg, count in rows}

    def upsert_record(
        self,
        registration_number: str,
        institution_name: str,
        name: str,
        degree: str | None = None,
        professional_title: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        postal_address: str | None = None,
        postal_code: str | None = None,
        country_or_region: str | None = None,
        province: str | None = None,
        city: str | None = None,
        is_principal_investigator: int = 0,
        first_public_info_date: date | None = None,
        trial_classification: str | None = None,
        trial_phase: str | None = None,
        trial_phase_clean: str | None = None,
        design_type: str | None = None,
        trial_scope: str | None = None,
        trial_status: str | None = None,
        *,
        commit: bool = True,
    ) -> None:
        """按 ``(registration_number, institution_name, name)`` upsert.

        更新时有值优先；``is_principal_investigator`` 曾为 1 则保持 1；
        ``trial_phase_clean`` 仅在现有值为空时补写，避免覆盖人工修正结果。

        Args:
            registration_number: 登记号
            institution_name: 所属机构名称
            name: 研究者姓名
            degree: 学位
            professional_title: 职称
            phone: 电话
            email: 邮箱
            postal_address: 通讯地址
            postal_code: 邮编
            country_or_region: 国家或地区
            province: 省州
            city: 市
            is_principal_investigator: 是否主要研究者0/1默认 0
            first_public_info_date: 首次公示信息日期
            trial_classification: 试验分类
            trial_phase: 试验分期原始值
            trial_phase_clean: 试验分期清洗值
            design_type: 设计类型
            trial_scope: 试验范围
            trial_status: 试验状态
            commit: 是否自动提交默认 ``True``
        """
        rn = (registration_number or "").strip()
        inst = (institution_name or "").strip()
        nm = (name or "").strip()
        if not rn or not inst or not nm:
            return

        existing = self.get_or_none(registration_number=rn, institution_name=inst, name=nm)

        if existing:
            if degree:
                setattr(existing, "degree", degree)

            if professional_title:
                setattr(existing, "professional_title", professional_title)

            if phone:
                setattr(existing, "phone", phone)

            if email:
                setattr(existing, "email", email)

            if postal_address:
                setattr(existing, "postal_address", postal_address)

            if postal_code:
                setattr(existing, "postal_code", postal_code)

            if country_or_region:
                setattr(existing, "country_or_region", country_or_region)

            if province:
                setattr(existing, "province", province)

            if city:
                setattr(existing, "city", city)

            update_fields = {
                "first_public_info_date": first_public_info_date,
                "trial_classification": trial_classification,
                "trial_phase": trial_phase,
                "design_type": design_type,
                "trial_scope": trial_scope,
                "trial_status": trial_status,
            }
            for field_name, value in update_fields.items():
                if value is not None and value != "":
                    setattr(existing, field_name, value)

            if trial_phase_clean and not (getattr(existing, "trial_phase_clean", None) or "").strip():
                setattr(existing, "trial_phase_clean", trial_phase_clean)

            new_pi = 1 if (int(getattr(existing, "is_principal_investigator") or 0) == 1 or is_principal_investigator == 1) else 0
            setattr(existing, "is_principal_investigator", new_pi)
            if commit:
                self._finalize(commit=True)
        else:
            data = dict(
                registration_number=rn,
                institution_name=inst,
                name=nm,
                degree=degree or None,
                professional_title=professional_title or None,
                phone=phone or None,
                email=email or None,
                postal_address=postal_address or None,
                postal_code=postal_code or None,
                country_or_region=country_or_region or None,
                province=province or None,
                city=city or None,
                is_principal_investigator=1 if is_principal_investigator == 1 else 0,
                first_public_info_date=first_public_info_date,
                trial_classification=trial_classification,
                trial_phase=trial_phase,
                trial_phase_clean=trial_phase_clean,
                design_type=design_type,
                trial_scope=trial_scope,
                trial_status=trial_status,
            )
            self.session.add(self.model(**data))
            if commit:
                self._finalize(commit=True)
            else:
                self.session.flush()

    def _processable_filter(self):
        """可写入研究者汇总表的有效记录过滤条件."""
        m = self.model
        return (
            func.trim(func.coalesce(m.registration_number, "")) != "",
            func.trim(func.coalesce(m.institution_name, "")) != "",
            func.trim(func.coalesce(m.name, "")) != "",
        )

    def count_processable(self) -> int:
        """统计可处理的 CDE 研究者记录数."""
        return self.session.query(self.model).filter(*self._processable_filter()).count()

    def get_processable_id_bounds(self) -> tuple[int, int] | None:
        """获取可处理 CDE 研究者记录的最小和最大 id。"""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).filter(*self._processable_filter()).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_processable_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内真实可处理的 CDE 研究者记录数。"""
        return (
            self.session.query(self.model)
            .filter(
                *self._processable_filter(),
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def fetch_processable_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """按 id keyset 窗口读取可处理的 CDE 研究者记录。"""
        rows = (
            self.session.query(self.model)
            .filter(
                *self._processable_filter(),
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "name": r.name,
                "degree": r.degree,
                "professional_title": r.professional_title,
                "phone": r.phone,
                "email": r.email,
                "country_or_region": r.country_or_region,
                "province": r.province,
                "city": r.city,
                "postal_address": r.postal_address,
            }
            for r in rows
        ]

    def list_all_for_entity_statistics(self) -> list[dict[str, Any]]:
        """读取研究者明细，供实体维度统计聚合使用。"""
        rows = self.session.query(self.model).order_by(self.model.id).all()
        return [
            {
                "registration_number": row.registration_number,
                "name": row.name,
                "clean_name": row.clean_name,
                "institution_name": row.institution_name,
                "institution_clean_name": row.institution_clean_name,
                "is_principal_investigator": row.is_principal_investigator,
                "first_public_info_date": row.first_public_info_date,
                "trial_classification": row.trial_classification,
                "trial_phase": row.trial_phase,
                "trial_phase_clean": row.trial_phase_clean,
                "design_type": row.design_type,
                "trial_scope": row.trial_scope,
                "trial_status": row.trial_status,
            }
            for row in rows
        ]

    def fetch_processable_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页读取可处理的 CDE 研究者记录."""
        rows = self.session.query(self.model).filter(*self._processable_filter()).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "name": r.name,
                "degree": r.degree,
                "professional_title": r.professional_title,
                "phone": r.phone,
                "email": r.email,
                "country_or_region": r.country_or_region,
                "province": r.province,
                "city": r.city,
                "postal_address": r.postal_address,
            }
            for r in rows
        ]

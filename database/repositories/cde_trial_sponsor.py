"""cde_trial_sponsor -- Repository

申办方明细按 (registration_number, name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_sponsor.py``

"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func

from database.models import CDETrialSponsor
from database.repositories.base import BaseRepository


class CDETrialSponsorRepository(BaseRepository[CDETrialSponsor]):
    model = CDETrialSponsor

    def list_by_registration_number(self, reg: str) -> list[CDETrialSponsor]:
        """按登记号查询申办方列表。"""
        return self.list_by(registration_number=reg, limit=-1)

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
    ) -> list[CDETrialSponsor]:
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

    def upsert_record(
        self,
        registration_number: str,
        name: str,
        contact_name: str | None = None,
        contact_landline: str | None = None,
        contact_mobile: str | None = None,
        contact_email: str | None = None,
        contact_postal_address: str | None = None,
        contact_postal_code: str | None = None,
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
        """按 ``(registration_number, name)`` upsert 申办方明细.

        更新时联系人与试验维度字段有值则更新；
        ``trial_phase_clean`` 仅在现有值为空时补写，避免覆盖人工修正结果。

        Args:
            registration_number: 登记号
            name: 申办方/机构名称
            contact_name: 联系人姓名
            contact_landline: 联系人座机
            contact_mobile: 联系人手机
            contact_email: 联系人邮箱
            contact_postal_address: 联系人通讯地址
            contact_postal_code: 联系人邮编
            first_public_info_date: 首次公示信息日期
            trial_classification: 试验分类
            trial_phase: 试验分期原始值
            trial_phase_clean: 试验分期清洗值
            design_type: 设计类型
            trial_scope: 试验范围
            trial_status: 试验状态
            commit: 是否自动提交
        """
        rn = (registration_number or "").strip()
        inst = (name or "").strip()
        if not rn or not inst:
            return

        existing = self.get_or_none(registration_number=rn, name=inst)

        if existing:
            if contact_name:
                setattr(existing, "contact_name", contact_name)

            if contact_landline:
                setattr(existing, "contact_landline", contact_landline)

            if contact_mobile:
                setattr(existing, "contact_mobile", contact_mobile)

            if contact_email:
                setattr(existing, "contact_email", contact_email)

            if contact_postal_address:
                setattr(existing, "contact_postal_address", contact_postal_address)

            if contact_postal_code:
                setattr(existing, "contact_postal_code", contact_postal_code)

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

            if commit:
                self._finalize(commit=True)
        else:
            data = dict(
                registration_number=rn,
                name=inst,
                contact_name=contact_name or None,
                contact_landline=contact_landline or None,
                contact_mobile=contact_mobile or None,
                contact_email=contact_email or None,
                contact_postal_address=contact_postal_address or None,
                contact_postal_code=contact_postal_code or None,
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

    def list_all_for_entity_statistics(self) -> list[dict[str, date | str | None]]:
        """读取申办方明细，供实体维度统计聚合使用。"""
        rows = self.session.query(self.model).order_by(self.model.id).all()
        return [
            {
                "registration_number": row.registration_number,
                "name": row.name,
                "clean_name": row.clean_name,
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

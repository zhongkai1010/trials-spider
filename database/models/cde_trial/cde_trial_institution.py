"""参与机构明细表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDETrialInstitution(BaseModel):
    """参与机构明细表"""

    __tablename__ = "cde_trial_institution"
    __table_args__ = (
        Index("idx_cde_trial_institution_registration_number", "registration_number"),
        Index("idx_cde_trial_institution_institution_name", "institution_name"),
        Index("idx_cde_trial_institution_institution_clean_name", "institution_clean_name"),
        Index("idx_cde_trial_institution_first_public_info_date", "first_public_info_date"),
        Index("idx_cde_trial_institution_trial_classification", "trial_classification"),
        Index("idx_cde_trial_institution_trial_phase", "trial_phase"),
        Index("idx_cde_trial_institution_trial_phase_clean", "trial_phase_clean"),
        Index("idx_cde_trial_institution_design_type", "design_type"),
        Index("idx_cde_trial_institution_trial_scope", "trial_scope"),
        Index("idx_cde_trial_institution_trial_status", "trial_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    institution_clean_name: Mapped[str | None] = mapped_column(String, comment="机构清洗名称")
    first_public_info_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="首次公示信息日期")
    trial_classification: Mapped[str | None] = mapped_column(String, comment="试验分类")
    trial_phase: Mapped[str | None] = mapped_column(String, comment="试验分期原始值")
    trial_phase_clean: Mapped[str | None] = mapped_column(String, comment="试验分期清洗值")
    design_type: Mapped[str | None] = mapped_column(String, comment="设计类型")
    trial_scope: Mapped[str | None] = mapped_column(String, comment="试验范围")
    trial_status: Mapped[str | None] = mapped_column(String, comment="试验状态")
    country_or_region: Mapped[str | None] = mapped_column(String, comment="国家或地区")
    province: Mapped[str | None] = mapped_column(String, comment="省（州）")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    postal_address: Mapped[str | None] = mapped_column(String, comment="通讯地址")
    is_lead_unit: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否组长单位（0/1）")

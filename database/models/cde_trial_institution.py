"""参与机构明细表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class CDETrialInstitution(BaseModel):
    """参与机构明细表"""

    __tablename__ = "cde_trial_institution"
    __table_args__ = (
        Index("idx_cde_trial_institution_institution_name", "institution_name"),
        Index("idx_cde_trial_institution_registration_number", "registration_number"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    institution_clean_name: Mapped[str | None] = mapped_column(String, comment="机构清洗名称")
    country_or_region: Mapped[str | None] = mapped_column(String, comment="国家或地区")
    province: Mapped[str | None] = mapped_column(String, comment="省（州）")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    postal_address: Mapped[str | None] = mapped_column(String, comment="通讯地址")
    is_lead_unit: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否组长单位（0/1）")

"""申办方明细表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class CDETrialSponsor(BaseModel):
    """申办方明细表"""

    __tablename__ = "cde_trial_sponsor"
    __table_args__ = (
        Index("idx_cde_trial_sponsor_institution_name", "institution_name"),
        Index("idx_cde_trial_sponsor_registration_number", "registration_number"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    institution_name: Mapped[str] = mapped_column(String, nullable=False, comment="申办方/机构名称")
    institution_clean_name: Mapped[str | None] = mapped_column(String, comment="机构清洗名称")
    contact_name: Mapped[str | None] = mapped_column(String, comment="联系人姓名")
    contact_landline: Mapped[str | None] = mapped_column(String, comment="联系人座机")
    contact_mobile: Mapped[str | None] = mapped_column(String, comment="联系人手机")
    contact_email: Mapped[str | None] = mapped_column(String, comment="联系人邮箱")
    contact_postal_address: Mapped[str | None] = mapped_column(String, comment="联系人通讯地址")
    contact_postal_code: Mapped[str | None] = mapped_column(String, comment="联系人邮编")

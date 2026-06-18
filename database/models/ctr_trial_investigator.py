"""ChiCTR 研究者表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class CTRTrialInvestigator(BaseModel):
    """ChiCTR 研究者表"""

    __tablename__ = "ctr_trial_investigator"
    __table_args__ = (
        Index("idx_ctr_trial_investigator_institution_name", "institution_name"),
        Index("idx_ctr_trial_investigator_registration_number", "registration_number"),
        Index(
            "idx_ctr_trial_investigator_unique",
            "registration_number",
            "institution_name",
            "investigator_name",
            unique=True))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="注册号")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    institution_clean_name: Mapped[str | None] = mapped_column(String, comment="机构清洗名称")
    investigator_name: Mapped[str | None] = mapped_column(String, comment="研究者姓名")
    investigator_clean_name: Mapped[str | None] = mapped_column(String, comment="研究者清洗名称")
    phone: Mapped[str | None] = mapped_column(String, comment="电话")
    fax: Mapped[str | None] = mapped_column(String, comment="传真")
    email: Mapped[str | None] = mapped_column(String, comment="邮箱")
    country: Mapped[str | None] = mapped_column(String, comment="国家")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    district: Mapped[str | None] = mapped_column(String, comment="区")
    address: Mapped[str | None] = mapped_column(String, comment="详细地址")

"""ChiCTR 伦理委员会表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class CTRTrialEthic(BaseModel):
    """ChiCTR 伦理委员会表"""

    __tablename__ = "ctr_trial_ethic"
    __table_args__ = (
        Index("idx_ctr_trial_ethic_registration_number", "registration_number"),
        Index(
            "idx_ctr_trial_ethic_unique",
            "registration_number",
            "ethic_committee_name",
            unique=True))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="注册号")
    ethic_committee_name: Mapped[str | None] = mapped_column(String, comment="伦理委员会名称(中文)")
    clean_name: Mapped[str | None] = mapped_column(String, comment="伦理委员会清洗名称")
    ethic_committee_name_en: Mapped[str | None] = mapped_column(String, comment="伦理委员会名称(英文)")
    ethic_committee_approved: Mapped[str | None] = mapped_column(String, comment="伦理委员会批准(中文)")
    ethic_committee_approved_en: Mapped[str | None] = mapped_column(String, comment="伦理委员会批准(英文)")
    ethic_committee_no: Mapped[str | None] = mapped_column(String, comment="伦理委员会批件号")
    ethic_committee_file: Mapped[str | None] = mapped_column(String, comment="伦理委员会批件文件")
    ethic_committee_approval_date: Mapped[str | None] = mapped_column(String, comment="伦理委员会批准日期")
    ethic_committee_contact_name: Mapped[str | None] = mapped_column(String, comment="伦理委员会联系人(中文)")
    ethic_committee_contact_name_en: Mapped[str | None] = mapped_column(String, comment="伦理委员会联系人(英文)")
    ethic_committee_contact_address: Mapped[str | None] = mapped_column(String, comment="伦理委员会联系地址(中文)")
    ethic_committee_contact_address_en: Mapped[str | None] = mapped_column(String, comment="伦理委员会联系地址(英文)")
    ethic_committee_contact_phone: Mapped[str | None] = mapped_column(String, comment="伦理委员会联系电话")
    ethic_committee_contact_email: Mapped[str | None] = mapped_column(String, comment="伦理委员会联系邮箱")

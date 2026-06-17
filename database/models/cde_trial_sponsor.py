"""申办方明细表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDETrialSponsor(BaseModel):
    """申办方明细表"""

    __tablename__ = "cde_trial_sponsor"
    __table_args__ = (
        Index("idx_cde_trial_sponsor_institution_name", "institution_name"),
        Index("idx_cde_trial_sponsor_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, nullable=False, comment="申办方/机构名称")
    institution_clean_name = Column(String, comment="机构清洗名称")
    contact_name = Column(String, comment="联系人姓名")
    contact_landline = Column(String, comment="联系人座机")
    contact_mobile = Column(String, comment="联系人手机")
    contact_email = Column(String, comment="联系人邮箱")
    contact_postal_address = Column(String, comment="联系人通讯地址")
    contact_postal_code = Column(String, comment="联系人邮编")

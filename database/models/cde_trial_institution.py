"""参与机构明细表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDETrialInstitution(BaseModel):
    """参与机构明细表"""

    __tablename__ = "cde_trial_institution"
    __table_args__ = (
        Index("idx_cde_trial_institution_institution_name", "institution_name"),
        Index("idx_cde_trial_institution_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, comment="机构名称")
    institution_clean_name = Column(String, comment="机构清洗名称")
    country_or_region = Column(String, comment="国家或地区")
    province = Column(String, comment="省（州）")
    city = Column(String, comment="市")
    postal_address = Column(String, comment="通讯地址")
    is_lead_unit = Column(Integer, default=0, comment="是否组长单位（0/1）")

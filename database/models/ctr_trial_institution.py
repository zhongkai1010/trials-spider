"""ChiCTR 参与机构表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CTRTrialInstitution(BaseModel):
    """ChiCTR 参与机构表"""

    __tablename__ = "ctr_trial_institution"
    __table_args__ = (
        Index("idx_ctr_trial_institution_institution_name", "institution_name"),
        Index("idx_ctr_trial_institution_registration_number", "registration_number"),
        Index("idx_ctr_trial_institution_unique", "registration_number", "institution_name", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="注册号")
    institution_name = Column(String, nullable=False, comment="机构名称")
    institution_clean_name = Column(String, comment="机构清洗名称")
    organization_level = Column(String, comment="机构级别")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="详细地址")
    is_lead_unit = Column(Integer, nullable=False, default=0, comment="是否牵头单位")

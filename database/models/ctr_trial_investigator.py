"""ChiCTR 研究者表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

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
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="注册号")
    institution_name = Column(String, comment="机构名称")
    institution_clean_name = Column(String, comment="机构清洗名称")
    investigator_name = Column(String, comment="研究者姓名")
    investigator_clean_name = Column(String, comment="研究者清洗名称")
    phone = Column(String, comment="电话")
    fax = Column(String, comment="传真")
    email = Column(String, comment="邮箱")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="详细地址")

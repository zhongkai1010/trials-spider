"""研究者明细表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDETrialInvestigator(BaseModel):
    """研究者明细表"""

    __tablename__ = "cde_trial_investigator"
    __table_args__ = (
        Index("idx_cde_trial_investigator_institution_name", "institution_name"),
        Index("idx_cde_trial_investigator_name", "name"),
        Index("idx_cde_trial_investigator_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, nullable=False, comment="所属机构名称")
    institution_clean_name = Column(String, comment="机构清洗名称")
    name = Column(String, comment="研究者姓名")
    clean_name = Column(String, comment="研究者清洗名称")
    degree = Column(String, comment="学位")
    professional_title = Column(String, comment="职称")
    phone = Column(String, comment="电话")
    email = Column(String, comment="邮箱")
    postal_address = Column(String, comment="通讯地址")
    postal_code = Column(String, comment="邮编")
    country_or_region = Column(String, comment="国家或地区")
    province = Column(String, comment="省（州）")
    city = Column(String, comment="市")
    is_principal_investigator = Column(Integer, nullable=False, default=0, comment="是否主要研究者（0/1）")

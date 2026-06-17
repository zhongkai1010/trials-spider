"""CFDI 机构表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CFDIInstitution(BaseModel):
    """CFDI 机构表"""

    __tablename__ = "cfdi_institution"
    __table_args__ = (
        Index("idx_cfdi_institution_institution_name", "institution_name"),
        Index("idx_cfdi_institution_is_parsed", "is_parsed"),
        Index("idx_cfdi_institution_province", "province"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, unique=True, comment="登记号")
    institution_name = Column(String, comment="机构名称")
    institution_level = Column(String, comment="机构级别")
    address = Column(String, comment="地址")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    other_address = Column(String, comment="其他地址")
    contact_person = Column(String, comment="联系人")
    contact_info = Column(String, comment="联系方式")
    first_registration_time = Column(String, comment="首次注册时间")
    registration_time = Column(String, comment="注册时间")
    registration_status = Column(String, comment="注册状态")
    registered_specialty_and_principal_investigator = Column(Text, comment="注册专业和主要研究者")
    supervision_inspection_info = Column(Text, comment="监督检查信息")
    companyId = Column(String, comment="企业 ID")
    is_download = Column(Integer, default=0, comment="是否下载")
    is_manual = Column(Integer, default=0, comment="是否手动录入")
    is_update = Column(Integer, default=0, comment="是否已更新")
    is_parsed = Column(Integer, default=0, comment="是否已解析")

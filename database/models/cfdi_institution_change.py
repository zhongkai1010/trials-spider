"""CFDI 机构变更记录表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CFDIInstitutionChange(BaseModel):
    """CFDI 机构变更记录表"""

    __tablename__ = "cfdi_institution_change"
    __table_args__ = (
        Index("idx_cfdi_institution_change_registration_number", "registration_number"),
        Index("idx_cfdi_institution_change_source_time", "source_time"),
        Index(
            "idx_cfdi_institution_change_unique",
            "registration_number",
            "source_time",
            "compare_time",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    original_path_file = Column(String, comment="原路径文件")
    compare_path_file = Column(String, comment="比较路径文件")
    source_time = Column(String, comment="来源时间")
    compare_time = Column(String, comment="比较时间")
    institution_name_old = Column(String, comment="机构名称（旧值）")
    institution_name_new = Column(String, comment="机构名称（新值）")
    institution_level_old = Column(String, comment="机构级别（旧值）")
    institution_level_new = Column(String, comment="机构级别（新值）")
    address_old = Column(String, comment="地址（旧值）")
    address_new = Column(String, comment="地址（新值）")
    other_address_old = Column(String, comment="其他地址（旧值）")
    other_address_new = Column(String, comment="其他地址（新值）")
    contact_person_old = Column(String, comment="联系人（旧值）")
    contact_person_new = Column(String, comment="联系人（新值）")
    contact_info_old = Column(String, comment="联系方式（旧值）")
    contact_info_new = Column(String, comment="联系方式（新值）")
    first_registration_time_old = Column(String, comment="首次注册时间（旧值）")
    first_registration_time_new = Column(String, comment="首次注册时间（新值）")
    registration_time_old = Column(String, comment="注册时间（旧值）")
    registration_time_new = Column(String, comment="注册时间（新值）")
    registration_status_old = Column(String, comment="注册状态（旧值）")
    registration_status_new = Column(String, comment="注册状态（新值）")
    registered_specialty_and_principal_investigator_old = Column(Text, comment="注册专业和主要研究者（旧值）")
    registered_specialty_and_principal_investigator_new = Column(Text, comment="注册专业和主要研究者（新值）")
    supervision_inspection_info_old = Column(Text, comment="监督检查信息（旧值）")
    supervision_inspection_info_new = Column(Text, comment="监督检查信息（新值）")

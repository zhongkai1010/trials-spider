"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from databse.base import BaseModel


class TrialInvestigatorName(BaseModel):
    """研究者名称汇总表"""

    __tablename__ = "trials_investigator_name"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="研究者姓名")
    clean_name = Column(String, comment="清洗后姓名")
    institution_name = Column(String, comment="机构名称")
    institution_clean_name = Column(String, comment="清洗后机构名称")
    degree = Column(String, comment="学位")
    title = Column(String, comment="职称")
    phone = Column(String, comment="电话")
    email = Column(String, comment="邮箱")
    specialty_name = Column(String, comment="专业名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    source = Column(String, comment="来源（cde_trial/ctr_trial）")
    third_party_id = Column(String, comment="第三方ID")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="详细地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, institution_name, source, third_party_id)
    )


class TrialStandardInvestigator(BaseModel):
    """标准研究者表"""

    __tablename__ = "trials_standard_investigator"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="研究者姓名")
    clean_name = Column(String, comment="清洗后姓名")
    institution_name = Column(String, comment="机构名称")
    institution_clean_name = Column(String, comment="清洗后机构名称")
    degree = Column(String, comment="学位")
    title = Column(String, comment="职称")
    phone = Column(String, comment="电话")
    email = Column(String, comment="邮箱")
    specialty_name = Column(String, comment="专业名称")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="详细地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, institution_name)
    )

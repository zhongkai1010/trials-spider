"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from databse.base import BaseModel


class TrialCompanyName(BaseModel):
    """企业名称汇总表"""

    __tablename__ = "trials_company_name"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="企业名称")
    clean_name = Column(String, comment="清洗后名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    source = Column(String, comment="来源（cde/cde_trial/ctr_trial/cfdi）")
    third_party_id = Column(String, comment="第三方ID")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, third_party_id, source)
    )


class TrialStandardCompany(BaseModel):
    """标准企业表"""

    __tablename__ = "trials_standard_company"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="企业名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, clean_name)
    )

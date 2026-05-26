"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Float, Integer, String, Text, func

from databse.base import BaseModel


class TrialInstitutionName(BaseModel):
    """机构名称汇总表"""

    __tablename__ = "trials_institution_name"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="机构名称")
    clean_name = Column(String, comment="清洗后名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    source = Column(String, comment="来源（cde_trial/ctr_trial）")
    third_party_id = Column(String, comment="第三方ID")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

    __table_args__ = (
        # UNIQUE(name, third_party_id, source)
    )


class TrialStandardInstitution(BaseModel):
    """标准机构表"""

    __tablename__ = "trials_standard_institution"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="机构名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(String, server_default=func.datetime("now"), comment="创建时间")

    updated_at = Column(String, comment="更新时间")
    __table_args__ = (
        # UNIQUE(name, clean_name)
    )


class TrialInstitutionSimilarity(BaseModel):
    """机构名称相似度表"""

    __tablename__ = "trials_institution_similarity"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_name = Column(String, nullable=False, comment="源名称")
    source_name_len = Column(Integer, comment="源名称长度")
    source_province = Column(String, comment="源省份")
    source_city = Column(String, comment="源城市")
    source_district = Column(String, comment="源区县")
    target_name = Column(String, nullable=False, comment="目标名称")
    target_name_len = Column(Integer, comment="目标名称长度")
    target_province = Column(String, comment="目标省份")
    target_city = Column(String, comment="目标城市")
    target_district = Column(String, comment="目标区县")
    similarity = Column(Float, comment="相似度")
    source = Column(String, comment="来源")
    third_party_id = Column(String, comment="第三方ID")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, comment="更新时间")
    target_id = Column(Integer, comment="目标ID")

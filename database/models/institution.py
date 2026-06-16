"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Float, Index, Integer, String, Text

from database import BaseModel


class TrialInstitutionName(BaseModel):
    """机构名称汇总表"""

    __tablename__ = "trials_institution_name"
    __table_args__ = (
        Index("idx_trials_institution_name_category", "category"),
        Index("idx_trials_institution_name_category_manual_id", "category", "is_manual", "id"),
        Index("idx_trials_institution_name_category_manual_clean", "category", "is_manual", "clean_name"),
        Index("idx_trials_institution_name_source", "source"),
        Index("idx_trials_institution_name_third_party_id", "third_party_id"),
        Index(
            "idx_trials_institution_name_unique",
            "name",
            "third_party_id",
            "source",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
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


class TrialInstitution(BaseModel):
    """标准机构表"""

    __tablename__ = "trials_institution"
    __table_args__ = (
        Index("idx_trials_institution_clean_name", "clean_name"),
        Index(
            "idx_trials_institution_name_clean_name_unique",
            "name",
            "clean_name",
            unique=True,
        ),
        Index("idx_trials_institution_region", "country", "province", "city", "district"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="机构名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    registration_time = Column(String, comment="登记时间")
    source = Column(String, comment="数据来源")
    registration_status = Column(String, comment="登记状态")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")


class TrialInstitutionSimilarity(BaseModel):
    """机构名称相似度表"""

    __tablename__ = "trials_institution_similarity"
    __table_args__ = (
        Index("idx_trials_institution_similarity_source_name", "source_name"),
        Index("idx_trials_institution_similarity_target_id", "target_id"),
        Index("idx_trials_institution_similarity_target_name", "target_name"),
        Index("idx_trials_institution_similarity_third_party_id", "third_party_id"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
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
    target_id = Column(String(36), comment="目标唯一标识")

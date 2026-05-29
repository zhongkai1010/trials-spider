"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from databse import BaseModel


class TrialCompanyName(BaseModel):
    """企业名称汇总表"""

    __tablename__ = "trials_company_name"
    __table_args__ = (
        Index("idx_tcn_name", "name"),
        Index("idx_tcn_clean_name", "clean_name"),
        Index("idx_tcn_category", "category"),
        Index("idx_tcn_is_manual", "is_manual"),
        Index("idx_tcn_source", "source"),
        Index("idx_tcn_third_party_id", "third_party_id"),
        Index("idx_tcn_category_is_manual", "category", "is_manual"),
        Index("idx_tcn_is_manual_id", "is_manual", "id"),
        Index("idx_tcn_is_manual_clean_name", "is_manual", "clean_name"),
        Index(
            "uq_trial_company_name_name_third_party_id_source",
            "name",
            "third_party_id",
            "source",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, comment="企业名称")
    clean_name = Column(String, comment="清洗后名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    event_date = Column(String, comment="事件日期")
    event_summary = Column(String, comment="事件摘要")
    source = Column(String, comment="来源（cde/cde_trial/ctr_trial/cfdi）")
    third_party_id = Column(String, comment="第三方ID")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")


class TrialStandardCompany(BaseModel):
    """标准企业表"""

    __tablename__ = "trials_standard_company"
    __table_args__ = (
        Index("idx_tsc_name", "name"),
        Index("idx_tsc_clean_name", "clean_name"),
        Index("idx_tsc_is_manual", "is_manual"),
        Index("idx_tsc_region", "country", "province", "city", "district"),
        Index(
            "uq_trial_standard_company_name_clean_name",
            "name",
            "clean_name",
            unique=True,
        ),
    )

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

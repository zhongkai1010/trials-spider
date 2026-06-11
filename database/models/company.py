"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class TrialCompanyName(BaseModel):
    """企业名称汇总表"""

    __tablename__ = "trials_company_name"
    __table_args__ = (
        Index("idx_trials_company_name_name", "name"),
        Index("idx_trials_company_name_clean_name", "clean_name"),
        Index("idx_trials_company_name_category", "category"),
        Index("idx_trials_company_name_is_manual", "is_manual"),
        Index("idx_trials_company_name_source", "source"),
        Index("idx_trials_company_name_third_party_id", "third_party_id"),
        Index("idx_trials_company_name_category_is_manual", "category", "is_manual"),
        Index("idx_trials_company_name_category_manual_id", "category", "is_manual", "id"),
        Index("idx_trials_company_name_is_manual_id", "is_manual", "id"),
        Index("idx_trials_company_name_is_manual_clean_name", "is_manual", "clean_name"),
        Index(
            "uq_trials_company_name_name_third_party_id_source",
            "name",
            "third_party_id",
            "source",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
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


class TrialCompany(BaseModel):
    """标准企业表"""

    __tablename__ = "trials_company"
    __table_args__ = (
        Index("idx_trials_company_name", "name"),
        Index("idx_trials_company_clean_name", "clean_name"),
        Index("idx_trials_company_category", "category"),
        Index("idx_trials_company_is_manual", "is_manual"),
        Index("idx_trials_company_match_status", "match_status"),
        Index("idx_trials_company_cn_match_pending", "category", "is_manual", "match_status"),
        Index("idx_trials_company_cn_match_pending_id", "category", "is_manual", "match_status", "id"),
        Index("idx_trials_company_region", "country", "province", "city", "district"),
        Index(
            "uq_trials_company_name_clean_name",
            "name",
            "clean_name",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name = Column(String, nullable=False, comment="企业名称")
    clean_name = Column(String, comment="清洗后名称")
    category = Column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    aliases = Column(Text, comment="别名列表")
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")
    license_number = Column(String, comment="许可证编号")
    unified_social_credit_code = Column(String, comment="统一社会信用代码")
    classification_code = Column(String, comment="分类码")
    legal_representative = Column(String, comment="法定代表人")
    enterprise_principal = Column(String, comment="企业负责人")
    quality_principal = Column(String, comment="质量负责人")
    production_principal = Column(String, comment="生产负责人")
    quality_authorized_person = Column(String, comment="质量受权人")
    production_scope = Column(Text, comment="生产范围")
    issuing_authority = Column(String, comment="发证机关")
    valid_until = Column(String, comment="有效期至")
    issue_date = Column(String, comment="发证日期")
    remarks = Column(Text, comment="备注")
    license_status = Column(String, comment="许可证状态")
    match_status = Column(Integer, nullable=False, default=0, comment="NMPA匹配状态（0未匹配/1已匹配）")
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")

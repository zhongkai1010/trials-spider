"""企业事件汇总表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class TrialCompanyEvent(BaseModel):
    """企业事件汇总表"""

    __tablename__ = "trials_company_event"
    __table_args__ = (
        Index("idx_trials_company_event_name", "name"),
        Index("idx_trials_company_event_clean_name", "clean_name"),
        Index("idx_trials_company_event_category", "category"),
        Index("idx_trials_company_event_is_manual", "is_manual"),
        Index("idx_trials_company_event_source", "source"),
        Index("idx_trials_company_event_third_party_id", "third_party_id"),
        Index("idx_trials_company_event_category_is_manual", "category", "is_manual"),
        Index("idx_trials_company_event_category_manual_id", "category", "is_manual", "id"),
        Index("idx_trials_company_event_is_manual_id", "is_manual", "id"),
        Index("idx_trials_company_event_is_manual_clean_name", "is_manual", "clean_name"),
        Index(
            "uq_trials_company_event_name_third_party_id_source",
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

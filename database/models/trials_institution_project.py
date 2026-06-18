"""机构名称汇总表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class TrialInstitutionProject(BaseModel):
    """机构名称汇总表"""

    __tablename__ = "trials_institution_project"
    __table_args__ = (
        Index("idx_trials_institution_project_category", "category"),
        Index("idx_trials_institution_project_category_manual_id", "category", "is_manual", "id"),
        Index("idx_trials_institution_project_category_manual_clean", "category", "is_manual", "clean_name"),
        Index("idx_trials_institution_project_source", "source"),
        Index("idx_trials_institution_project_third_party_id", "third_party_id"),
        Index(
            "idx_trials_institution_project_unique",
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

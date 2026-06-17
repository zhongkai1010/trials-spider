"""机构名称相似度表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Float, Index, Integer, String

from database import BaseModel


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
    name = Column(String, nullable=False, comment="名称")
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

"""机构名称相似度表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class TrialInstitutionSimilarity(BaseModel):
    """机构名称相似度表"""

    __tablename__ = "trials_institution_similarity"
    __table_args__ = (
        Index("idx_trials_institution_similarity_source_name", "source_name"),
        Index("idx_trials_institution_similarity_target_name", "target_name"),
        Index("idx_trials_institution_similarity_target_aliase_name", "target_aliase_name"),
        Index("idx_trials_institution_similarity_third_party_id", "third_party_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="名称")
    source_name: Mapped[str] = mapped_column(String, nullable=False, comment="源名称")
    source_name_len: Mapped[int | None] = mapped_column(Integer, comment="源名称长度")
    source_province: Mapped[str | None] = mapped_column(String, comment="源省份")
    source_city: Mapped[str | None] = mapped_column(String, comment="源城市")
    source_district: Mapped[str | None] = mapped_column(String, comment="源区县")
    target_aliase_name: Mapped[str] = mapped_column(String, nullable=False, comment="目标别名（匹配到的标准 clean_name/alias）")
    target_aliase_name_len: Mapped[int | None] = mapped_column(Integer, comment="目标别名长度")
    target_province: Mapped[str | None] = mapped_column(String, comment="目标省份")
    target_city: Mapped[str | None] = mapped_column(String, comment="目标城市")
    target_district: Mapped[str | None] = mapped_column(String, comment="目标区县")
    similarity: Mapped[float | None] = mapped_column(Float, comment="相似度")
    source: Mapped[str | None] = mapped_column(String, comment="来源")
    third_party_id: Mapped[str | None] = mapped_column(String, comment="第三方ID")
    target_name: Mapped[str | None] = mapped_column(String(512), comment="目标标准机构名称（trials_institution.name）")

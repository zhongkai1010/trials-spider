"""直接审批公示表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEReviewDirect(BaseModel):
    """直接审批公示表"""

    __tablename__ = "cde_review_direct"
    __table_args__ = (
        Index("idx_cde_review_direct_acceptance_date", "acceptance_date"),
        Index("idx_cde_review_direct_created_at", "created_at"),
        Index("idx_cde_review_direct_drug_name", "drug_name"),
        Index("idx_cde_review_direct_drug_type", "drug_type"),
        Index("idx_cde_review_direct_publicity_type", "publicity_type"),
        Index("idx_cde_review_direct_updated_at", "updated_at"),
        Index("uq_cde_review_direct_accept_id", "accept_id", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="CDE 受理侧编码")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    acceptance_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="承办日期")
    publicity_type: Mapped[str | None] = mapped_column(String, comment="公示类型")

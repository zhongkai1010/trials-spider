"""新报品种公示表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEReviewNew(BaseModel):
    """新报品种公示表"""

    __tablename__ = "cde_review_new"
    __table_args__ = (
        Index("idx_cde_review_new_category", "category"),
        Index("idx_cde_review_new_center_entry_time", "center_entry_time"),
        Index("idx_cde_review_new_drug_name", "drug_name"),
        Index("idx_cde_review_new_publicity_type", "publicity_type"),
        Index("idx_cde_review_new_review_status", "review_status"),
        Index("idx_cde_review_new_review_task_class", "review_task_class"),
        Index("uq_cde_review_new_accept_id", "accept_id", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="CDE 受理侧编码")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称")
    acceptance_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="承办日期")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    center_entry_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="进入中心时间")
    review_status: Mapped[str | None] = mapped_column(String, comment="审评状态")
    pharmacology_toxicology: Mapped[str | None] = mapped_column(String, comment="药理毒理")
    clinical: Mapped[str | None] = mapped_column(String, comment="临床")
    pharmacy: Mapped[str | None] = mapped_column(String, comment="药学")
    statistics: Mapped[str | None] = mapped_column(String, comment="统计")
    clinical_pharmacology: Mapped[str | None] = mapped_column(String, comment="临床药理")
    compliance: Mapped[str | None] = mapped_column(String, comment="合规")
    remark: Mapped[str | None] = mapped_column(String, comment="备注")
    publicity_type: Mapped[str | None] = mapped_column(String, comment="公示类型")
    review_task_class: Mapped[str | None] = mapped_column(String, comment="审评任务分类")
    category: Mapped[str | None] = mapped_column(String, comment="类别")

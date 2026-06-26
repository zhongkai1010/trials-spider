"""补充申请公示表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEReviewSupplement(BaseModel):
    """补充申请公示表"""

    __tablename__ = "cde_review_supplement"
    __table_args__ = (
        Index("idx_cde_review_supplement_clinical", "clinical"),
        Index("idx_cde_review_supplement_clinical_pharmacology", "clinical_pharmacology"),
        Index("idx_cde_review_supplement_compliance", "compliance"),
        Index("idx_cde_review_supplement_created_at", "created_at"),
        Index("idx_cde_review_supplement_drug_name", "drug_name"),
        Index("idx_cde_review_supplement_pharmacology_toxicology", "pharmacology_toxicology"),
        Index("idx_cde_review_supplement_pharmacy", "pharmacy"),
        Index("idx_cde_review_supplement_publicity_type", "publicity_type"),
        Index("idx_cde_review_supplement_remark", "remark"),
        Index("idx_cde_review_supplement_review_branch", "review_branch"),
        Index("idx_cde_review_supplement_review_department", "review_department"),
        Index("idx_cde_review_supplement_review_status", "review_status"),
        Index("idx_cde_review_supplement_statistics", "statistics"),
        Index("idx_cde_review_supplement_task_start_time", "task_start_time"),
        Index("idx_cde_review_supplement_type", "type"),
        Index("idx_cde_review_supplement_updated_at", "updated_at"),
        Index("uq_cde_review_supplement_accept_id", "accept_id", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="CDE 受理侧编码")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称")
    acceptance_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="承办日期")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    task_start_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="任务启动时间")
    review_status: Mapped[str | None] = mapped_column(String, comment="审评状态")
    pharmacology_toxicology: Mapped[str | None] = mapped_column(String, comment="药理毒理")
    clinical: Mapped[str | None] = mapped_column(String, comment="临床")
    pharmacy: Mapped[str | None] = mapped_column(String, comment="药学")
    statistics: Mapped[str | None] = mapped_column(String, comment="统计")
    clinical_pharmacology: Mapped[str | None] = mapped_column(String, comment="临床药理")
    compliance: Mapped[str | None] = mapped_column(String, comment="合规")
    remark: Mapped[str | None] = mapped_column(String, comment="备注")
    publicity_type: Mapped[str | None] = mapped_column(String, comment="公示类型")
    review_department: Mapped[str | None] = mapped_column(String, comment="审评部")
    review_branch: Mapped[str | None] = mapped_column(String, comment="综合/专业")
    type: Mapped[str | None] = mapped_column(String, comment="类型")

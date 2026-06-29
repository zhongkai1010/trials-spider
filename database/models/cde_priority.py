"""优先审评表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEPriority(BaseModel):
    """优先审评表"""

    __tablename__ = "cde_priority"
    __table_args__ = (
        Index("idx_cde_priority_accept_id", "accept_id"),
        Index("idx_cde_priority_acceptance_date", "acceptance_date"),
        Index("idx_cde_priority_acceptid_code", "acceptid_code"),
        Index("idx_cde_priority_application_date", "application_date"),
        Index("idx_cde_priority_created_at", "created_at"),
        Index("idx_cde_priority_dosage_form", "dosage_form"),
        Index("idx_cde_priority_drug_name", "drug_name"),
        Index("idx_cde_priority_indication", "indication"),
        Index("idx_cde_priority_is_rare_disease", "is_rare_disease"),
        Index("idx_cde_priority_paid_code", "paid_code"),
        Index("idx_cde_priority_publicity_date", "publicity_date"),
        Index("idx_cde_priority_reason", "reason"),
        Index("idx_cde_priority_registrant", "registrant"),
        Index("idx_cde_priority_specification", "specification"),
        Index("idx_cde_priority_status", "status"),
        Index("idx_cde_priority_updated_at", "updated_at"),
        Index("uq_cde_priority_prid_code", "prid_code", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    registrant: Mapped[str | None] = mapped_column(String, comment="注册申请人")
    acceptance_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="承办日期")
    application_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="申请日期")
    publicity_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="公示日期")
    status: Mapped[str | None] = mapped_column(String, comment="状态")
    is_rare_disease: Mapped[str | None] = mapped_column(String, comment="是否罕见病药物")
    dosage_form: Mapped[str | None] = mapped_column(String, comment="剂型")
    specification: Mapped[str | None] = mapped_column(String, comment="规格")
    indication: Mapped[str | None] = mapped_column(Text, comment="适应症")
    reason: Mapped[str | None] = mapped_column(Text, comment="优先审评理由")
    paid_code: Mapped[str | None] = mapped_column(String, comment="PAID 编码")
    prid_code: Mapped[str | None] = mapped_column(String, comment="PRID 编码")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="受理侧编码")

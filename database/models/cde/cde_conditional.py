"""附条件批准品种表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEConditional(BaseModel):
    """附条件批准品种表"""

    __tablename__ = "cde_conditional"
    __table_args__ = (
        Index("idx_cde_conditional_certificate_validity", "certificate_validity"),
        Index("idx_cde_conditional_conditional_approval_date", "conditional_approval_date"),
        Index("idx_cde_conditional_conditional_study_years", "conditional_study_years"),
        Index("idx_cde_conditional_indication", "indication"),
        Index("idx_cde_conditional_marketing_authorization_holder", "marketing_authorization_holder"),
        Index("idx_cde_conditional_variety_status", "variety_status"),
        Index("uq_cde_conditional_variety_name_indication", "variety_name", "indication", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    variety_name: Mapped[str | None] = mapped_column(String, comment="品种名称")
    marketing_authorization_holder: Mapped[str | None] = mapped_column(String, comment="上市许可持有人")
    indication: Mapped[str | None] = mapped_column(String, comment="适应症")
    conditional_approval_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="附条件批准时间")
    conditional_study_years: Mapped[str | None] = mapped_column(String, comment="研究时限")
    certificate_validity: Mapped[str | None] = mapped_column(String, comment="注册证书有效期")
    variety_status: Mapped[str | None] = mapped_column(String, comment="品种状态")

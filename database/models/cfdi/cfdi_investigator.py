"""CFDI 研究者/注册专业明细表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CFDIInvestigator(BaseModel):
    """CFDI 研究者/注册专业明细表"""

    __tablename__ = "cfdi_investigator"
    __table_args__ = (
        Index("idx_cfdi_investigator_principal_investigator", "principal_investigator"),
        Index("idx_cfdi_investigator_registration_number", "registration_number"),
        Index("idx_cfdi_investigator_is_cancelled", "is_cancelled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    specialty_name: Mapped[str] = mapped_column(String, nullable=False, comment="专业名称")
    principal_investigator: Mapped[str] = mapped_column(String, nullable=False, comment="主要研究者")
    title: Mapped[str | None] = mapped_column(String, comment="职称")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="注册时间")
    is_cancelled: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否注销 0/1")

"""CFDI 监督检查信息表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CFDIInspection(BaseModel):
    """CFDI 监督检查信息表"""

    __tablename__ = "cfdi_inspection"
    __table_args__ = (Index("idx_cfdi_inspection_inspection_date", "inspection_date"), Index("idx_cfdi_inspection_registration_number", "registration_number"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    inspection_date: Mapped[date] = mapped_column(FlexibleDate, nullable=False, comment="检查日期")
    inspection_category: Mapped[str | None] = mapped_column(String, comment="检查类别")
    inspection_result: Mapped[str | None] = mapped_column(String, comment="检查结果")
    handling_status: Mapped[str | None] = mapped_column(String, comment="处理状态")

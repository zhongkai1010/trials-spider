"""受理品种表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEAccept(BaseModel):
    """受理品种表"""

    __tablename__ = "cde_accept"
    __table_args__ = (Index("idx_cde_accept_accept_id", "accept_id"), Index("uq_cde_accept_acceptid_code", "acceptid_code", unique=True))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="CDE 受理侧编码")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    application_type: Mapped[str | None] = mapped_column(String, comment="申请类型")
    registration_class: Mapped[str | None] = mapped_column(String, comment="注册分类")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称")
    acceptance_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="承办日期")

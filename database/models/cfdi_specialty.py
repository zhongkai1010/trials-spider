"""CFDI 备案专业表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CFDISpecialty(BaseModel):
    """CFDI 备案专业表"""

    __tablename__ = "cfdi_specialty"
    __table_args__ = (
        UniqueConstraint("specialty_code", name="uq_cfdi_specialty_code"),
        Index("idx_cfdi_specialty_parent_code", "parent_specialty_code"),
        Index("idx_cfdi_specialty_level", "specialty_level"),
        Index("idx_cfdi_specialty_name", "specialty_name"),
        Index("idx_cfdi_specialty_sort_order", "sort_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    specialty_code: Mapped[str] = mapped_column(String, nullable=False, comment="专业编码")
    parent_specialty_code: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("'0'"),
        comment="父级专业编码",
    )
    specialty_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="专业层级",
    )
    specialty_name: Mapped[str] = mapped_column(String, nullable=False, comment="专业名称")
    full_name: Mapped[str] = mapped_column(String, nullable=False, comment="完整名称")
    status_code: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("'1'"),
        comment="状态编码",
    )
    source_pk_id: Mapped[str | None] = mapped_column(String, comment="来源主键")
    source_work_id: Mapped[str | None] = mapped_column(String, comment="来源工作标识")
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="排序号",
    )
    institution_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="机构总数",
    )
    drug_institution_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="药物机构总数",
    )
    device_institution_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="器械机构总数",
    )
    investigator_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="研究者总数",
    )
    drug_investigator_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="药物研究者总数",
    )
    device_investigator_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        comment="器械研究者总数",
    )

"""临床试验默示许可表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDEDefault(BaseModel):
    """临床试验默示许可表"""

    __tablename__ = "cde_default"
    __table_args__ = (
        Index("idx_cde_default_accept_id", "accept_id"),
        Index("idx_cde_default_applicant_name", "applicant_name"),
        Index("idx_cde_default_drug_name", "drug_name"),
        Index("idx_cde_default_indication", "indication"),
        Index("idx_cde_default_registration_class", "registration_class"),
        Index("uq_cde_default_nid_code", "nid_code", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理号")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="CDE 受理侧编码")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    applicant_name: Mapped[str | None] = mapped_column(String, comment="申请人名称")
    indication: Mapped[str | None] = mapped_column(String, comment="适应症")
    registration_class: Mapped[str | None] = mapped_column(String, comment="注册分类")
    nid_code: Mapped[str | None] = mapped_column(String, comment="NID 编码")

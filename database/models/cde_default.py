"""临床试验默示许可表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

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

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    applicant_name = Column(String, comment="申请人名称")
    indication = Column(String, comment="适应症")
    registration_class = Column(String, comment="注册分类")
    nid_code = Column(String, comment="NID 编码")

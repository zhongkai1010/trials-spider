"""受理品种表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CDEAccept(BaseModel):
    """受理品种表"""

    __tablename__ = "cde_accept"
    __table_args__ = (
        Index("idx_cde_accept_accept_id", "accept_id"),
        Index("uq_cde_accept_acceptid_code", "acceptid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    accept_id = Column(String, comment="受理号")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    application_type = Column(String, comment="申请类型")
    registration_class = Column(String, comment="注册分类")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")

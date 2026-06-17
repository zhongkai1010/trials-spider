"""CFDI 研究者/注册专业明细表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CFDIInvestigator(BaseModel):
    """CFDI 研究者/注册专业明细表"""

    __tablename__ = "cfdi_investigator"
    __table_args__ = (
        Index("idx_cfdi_investigator_principal_investigator", "principal_investigator"),
        Index("idx_cfdi_investigator_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, comment="机构名称")
    specialty_name = Column(String, nullable=False, comment="专业名称")
    principal_investigator = Column(String, nullable=False, comment="主要研究者")
    title = Column(String, comment="职称")
    registration_time = Column(String, comment="注册时间")

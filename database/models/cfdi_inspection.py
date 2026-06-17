"""CFDI 监督检查信息表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class CFDIInspection(BaseModel):
    """CFDI 监督检查信息表"""

    __tablename__ = "cfdi_inspection"
    __table_args__ = (
        Index("idx_cfdi_inspection_inspection_date", "inspection_date"),
        Index("idx_cfdi_inspection_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, comment="机构名称")
    inspection_date = Column(String, nullable=False, comment="检查日期")
    inspection_category = Column(String, comment="检查类别")
    inspection_result = Column(String, comment="检查结果")
    handling_status = Column(String, comment="处理状态")

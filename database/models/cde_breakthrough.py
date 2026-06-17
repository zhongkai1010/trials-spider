"""突破性治疗表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CDEBreakthrough(BaseModel):
    """突破性治疗表"""

    __tablename__ = "cde_breakthrough"
    __table_args__ = (
        Index("idx_cde_breakthrough_accept_id", "accept_id"),
        Index("idx_cde_breakthrough_acceptid_code", "acceptid_code"),
        Index("idx_cde_breakthrough_application_date", "application_date"),
        Index("idx_cde_breakthrough_bcaid_code", "bcaid_code"),
        Index("idx_cde_breakthrough_created_at", "created_at"),
        Index("idx_cde_breakthrough_drug_name", "drug_name"),
        Index("idx_cde_breakthrough_indication", "indication"),
        Index("idx_cde_breakthrough_is_rare_disease", "is_rare_disease"),
        Index("idx_cde_breakthrough_publicity_date", "publicity_date"),
        Index("idx_cde_breakthrough_publicity_deadline", "publicity_deadline"),
        Index("idx_cde_breakthrough_reason", "reason"),
        Index("idx_cde_breakthrough_registrant", "registrant"),
        Index("idx_cde_breakthrough_updated_at", "updated_at"),
        Index("uq_cde_breakthrough_bcnid_code", "bcnid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    registrant = Column(String, comment="注册申请人")
    application_date = Column(String, comment="申请日期")
    publicity_date = Column(String, comment="公示日期")
    publicity_deadline = Column(String, comment="公示截止日期")
    is_rare_disease = Column(String, comment="是否罕见病药物")
    indication = Column(Text, comment="适应症")
    reason = Column(Text, comment="拟纳入理由")
    acceptid_code = Column(String, comment="受理侧编码")
    bcaid_code = Column(String, comment="BCAID 编码")
    bcnid_code = Column(String, comment="BCNID 编码")

"""上市药品目录表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CDEMarketDrug(BaseModel):
    """上市药品目录表"""

    __tablename__ = "cde_market_drug"
    __table_args__ = (
        Index("idx_cde_market_drug_accept_id", "accept_id"),
        Index("idx_cde_market_drug_createddate", "createddate"),
        Index("idx_cde_market_drug_drgnamecn", "drgnamecn"),
        Index("idx_cde_market_drug_is_downloaded", "is_downloaded"),
        Index("idx_cde_market_drug_public_notice_date", "public_notice_date"),
        Index("idx_cde_market_drug_registerkind", "registerkind"),
        Index("uq_cde_market_drug_acceptid_code", "acceptid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理侧 ID")
    acceptid_code = Column(String, comment="受理侧编码")
    createddate = Column(String, comment="创建日期")
    companys = Column(String, comment="企业名称")
    drgnamecn = Column(String, comment="药品中文名称")
    drug_type = Column(String, comment="药品类型")
    registerkind = Column(String, comment="注册分类")
    attachment = Column(Text, comment="附件")
    is_downloaded = Column(Integer, nullable=False, default=0, comment="是否下载")
    public_notice_date = Column(String, comment="公示日期")

"""上市药品目录表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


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

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id: Mapped[str | None] = mapped_column(String, comment="受理侧 ID")
    acceptid_code: Mapped[str | None] = mapped_column(String, comment="受理侧编码")
    createddate: Mapped[date | None] = mapped_column(FlexibleDate, comment="创建日期")
    companys: Mapped[str | None] = mapped_column(String, comment="企业名称")
    drgnamecn: Mapped[str | None] = mapped_column(String, comment="药品中文名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型")
    registerkind: Mapped[str | None] = mapped_column(String, comment="注册分类")
    attachment: Mapped[str | None] = mapped_column(Text, comment="附件")
    is_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否下载")
    public_notice_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="公示日期")

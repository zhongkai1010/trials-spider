"""ChiCTR 临床试验主表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CTRTrial(BaseModel):
    """ChiCTR 临床试验主表"""

    __tablename__ = "ctr_trial"
    __table_args__ = (
        Index("idx_ctr_trial_delete_status", "delete_status"),
        Index("idx_ctr_trial_is_download", "is_download"),
        Index("idx_ctr_trial_registration_number_unique", "registration_number", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="注册号")
    research_title: Mapped[str | None] = mapped_column(String, comment="研究标题")
    institution: Mapped[str | None] = mapped_column(String, comment="研究机构")
    trial_id: Mapped[str | None] = mapped_column(String, comment="试验ID")
    research_type: Mapped[str | None] = mapped_column(String, comment="研究类型")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="注册时间")
    history_url: Mapped[str | None] = mapped_column(String, comment="历史URL")
    is_download: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否已下载")
    is_update: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否已更新")
    delete_status: Mapped[int | None] = mapped_column(Integer, default=0, comment="删除状态")

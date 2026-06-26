"""ChiCTR 版本变更表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CTRTrialChange(BaseModel):
    """ChiCTR 版本变更表"""

    __tablename__ = "ctr_trial_change"
    __table_args__ = (
        Index("idx_ctr_trial_change_registration_number", "registration_number"),
        Index("idx_ctr_trial_change_unique", "registration_number", "version_time", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="注册号")
    version_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="版本时间")
    is_download: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否已下载")
    file_url: Mapped[str | None] = mapped_column(String, comment="文件URL")
    diff_data: Mapped[str | None] = mapped_column(Text, comment="差异数据")

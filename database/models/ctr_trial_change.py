"""ChiCTR 版本变更表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CTRTrialChange(BaseModel):
    """ChiCTR 版本变更表"""

    __tablename__ = "ctr_trial_change"
    __table_args__ = (
        Index("idx_ctr_trial_change_registration_number", "registration_number"),
        Index("idx_ctr_trial_change_unique", "registration_number", "version_time", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="注册号")
    version_time = Column(String, comment="版本时间")
    is_download = Column(Integer, nullable=False, default=0, comment="是否已下载")
    file_url = Column(String, comment="文件URL")
    diff_data = Column(Text, comment="差异数据")

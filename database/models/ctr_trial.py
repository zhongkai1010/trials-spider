"""ChiCTR 临床试验主表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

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

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="注册号")
    research_title = Column(String, comment="研究标题")
    institution = Column(String, comment="研究机构")
    trial_id = Column(String, comment="试验ID")
    research_type = Column(String, comment="研究类型")
    registration_time = Column(FlexibleDate, comment="注册时间")
    history_url = Column(String, comment="历史URL")
    is_download = Column(Integer, default=0, comment="是否已下载")
    is_update = Column(Integer, default=0, comment="是否已更新")
    delete_status = Column(Integer, default=0, comment="删除状态")

"""沟通交流表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDECommunication(BaseModel):
    """沟通交流表"""

    __tablename__ = "cde_communication"
    __table_args__ = (
        Index("idx_cde_communication_applicant_unit", "applicant_unit"),
        Index("idx_cde_communication_created_at", "created_at"),
        Index("idx_cde_communication_current_status", "current_status"),
        Index("idx_cde_communication_meeting_type", "meeting_type"),
        Index("idx_cde_communication_received_time", "received_time"),
        Index("idx_cde_communication_updated_at", "updated_at"),
        Index("uq_cde_communication_application_number", "application_number", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    application_number: Mapped[str | None] = mapped_column(String, comment="申请编号")
    applicant_unit: Mapped[str | None] = mapped_column(String, comment="申请单位")
    meeting_type: Mapped[str | None] = mapped_column(String, comment="会议类型")
    received_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="收到时间")
    current_status: Mapped[str | None] = mapped_column(String, comment="当前状态")

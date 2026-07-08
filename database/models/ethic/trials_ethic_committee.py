"""标准伦理委员会表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class TrialEthicCommittee(BaseModel):
    """标准伦理委员会表"""

    __tablename__ = "trials_ethic_committee"
    __table_args__ = (
        Index("idx_trials_ethic_committee_clean_name", "clean_name"),
        Index("idx_trials_ethic_committee_manual_id", "is_manual", "id"),
        Index("uq_trials_ethic_committee_name_clean_name", "name", "clean_name", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="伦理委员会名称")
    clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后名称")
    aliases: Mapped[str | None] = mapped_column(Text, comment="别名列表")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    district: Mapped[str | None] = mapped_column(String, comment="区")
    address: Mapped[str | None] = mapped_column(String, comment="地址")
    contacts: Mapped[str | None] = mapped_column(Text, comment="联系人JSON数组")
    is_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否手动录入")
    source: Mapped[str | None] = mapped_column(String, comment="数据来源")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="登记时间")

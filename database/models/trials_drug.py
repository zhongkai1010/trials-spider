"""标准药品表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class TrialDrug(BaseModel):
    """标准药品表"""

    __tablename__ = "trials_drug"
    __table_args__ = (Index("idx_trials_drug_clean_name", "clean_name"), Index("uq_trials_drug_name_clean_name", "name", "clean_name", unique=True))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="药品名称")
    clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后名称")
    aliases: Mapped[str | None] = mapped_column(Text, comment="别名列表")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form: Mapped[str | None] = mapped_column(String, comment="剂型")
    specification: Mapped[str | None] = mapped_column(String, comment="规格")
    is_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否手动录入")
    source: Mapped[str | None] = mapped_column(String, comment="数据来源")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="登记时间")

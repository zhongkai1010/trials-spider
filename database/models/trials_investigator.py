"""标准研究者表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class TrialInvestigator(BaseModel):
    """标准研究者表"""

    __tablename__ = "trials_investigator"
    __table_args__ = (
        Index("idx_trials_investigator_institution_clean_name", "institution_clean_name"),
        Index("idx_trials_investigator_institution_name", "institution_name"),
        Index("idx_trials_investigator_clean_name", "clean_name"),
        Index("idx_trials_investigator_clean_inst", "clean_name", "institution_clean_name"),
        Index("idx_trials_investigator_is_manual", "is_manual"),
        Index("idx_trials_investigator_name", "name"),
        Index("uq_trials_investigator_name_institution_name", "name", "institution_name", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="研究者姓名")
    clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后姓名")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    institution_clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后机构名称")
    degree: Mapped[str | None] = mapped_column(String, comment="学位")
    title: Mapped[str | None] = mapped_column(String, comment="职称")
    phone: Mapped[str | None] = mapped_column(String, comment="电话")
    email: Mapped[str | None] = mapped_column(String, comment="邮箱")
    specialty_name: Mapped[str | None] = mapped_column(String, comment="专业名称")
    aliases: Mapped[str | None] = mapped_column(Text, comment="别名列表")
    country: Mapped[str | None] = mapped_column(String, comment="国家")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    district: Mapped[str | None] = mapped_column(String, comment="区")
    address: Mapped[str | None] = mapped_column(String, comment="详细地址")
    is_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否手动录入")
    source: Mapped[str | None] = mapped_column(String, comment="数据来源")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="登记时间")

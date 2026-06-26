"""药品名称汇总表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class TrialDrugName(BaseModel):
    """药品名称汇总表"""

    __tablename__ = "trials_drug_name"
    __table_args__ = (
        Index("idx_trials_drug_name_name", "name"),
        Index("uq_trials_drug_name_name_third_party_id_source_company_name", "name", "third_party_id", "source", "company_name", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="药品名称")
    clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后名称")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药品类型（中药/化药/生物制品）")
    dosage_form: Mapped[str | None] = mapped_column(String, comment="剂型")
    specification: Mapped[str | None] = mapped_column(String, comment="规格")
    registration_class: Mapped[str | None] = mapped_column(String, comment="注册分类")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称（申请单位/注册申请人/上市许可持有人等）")
    company_clean_name: Mapped[str | None] = mapped_column(String, comment="企业清洗后名称")
    category: Mapped[str | None] = mapped_column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    event_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="事件日期")
    event_summary: Mapped[str | None] = mapped_column(Text, comment="事件摘要")
    source: Mapped[str | None] = mapped_column(String, comment="来源（cde/cde_trial）")
    third_party_id: Mapped[str | None] = mapped_column(String, comment="第三方ID")
    is_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否手动录入")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="登记时间")

"""伦理委员会审查信息明细表（与 cde_trials 主表一对多） ORM 模型."""

from __future__ import annotations

from datetime import date

from database.types import FlexibleDate

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDETrialEthic(BaseModel):
    """伦理委员会审查信息明细表（与 cde_trials 主表一对多）"""

    __tablename__ = "cde_trial_ethic"
    __table_args__ = (Index("idx_cde_trial_ethic_name", "name"), Index("idx_cde_trial_ethic_registration_number", "registration_number"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    name: Mapped[str | None] = mapped_column(String, comment="伦理委员会名称")
    clean_name: Mapped[str | None] = mapped_column(String, comment="伦理委员会清洗名称")
    review_conclusion: Mapped[str | None] = mapped_column(String, comment="审查结论")
    approval_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="批准日期")

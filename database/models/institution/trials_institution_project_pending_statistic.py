"""机构待处理项目名称统计表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class TrialInstitutionProjectPendingStatistic(BaseModel):
    """机构待处理项目名称统计表."""

    __tablename__ = "trials_institution_project_pending_statistic"
    __table_args__ = (
        Index("idx_trials_institution_project_pending_statistic_clean_name", "clean_name", unique=True),
        Index("idx_trials_institution_project_pending_statistic_project_count", "project_count"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    clean_name: Mapped[str] = mapped_column(String, nullable=False, comment="待处理机构清洗名称")
    project_count: Mapped[int] = mapped_column(Integer, default=0, comment="项目记录总数")
    cde_trial_count: Mapped[int] = mapped_column(Integer, default=0, comment="CDE 来源记录数")
    ctr_trial_count: Mapped[int] = mapped_column(Integer, default=0, comment="CTR 来源记录数")

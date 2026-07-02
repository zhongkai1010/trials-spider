"""研究者维度试验统计表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDETrialInvestigatorStatistic(BaseModel):
    """研究者维度试验统计表"""

    __tablename__ = "cde_trial_investigator_statistic"
    __table_args__ = (
        Index("idx_cde_trial_investigator_statistic_investigator_clean_name", "investigator_clean_name"),
        Index("idx_cde_trial_investigator_statistic_institution_clean_name", "institution_clean_name"),
        Index("idx_cde_trial_investigator_statistic_trial_count", "trial_count"),
        Index("idx_cde_trial_investigator_statistic_first_public_info_date_min", "first_public_info_date_min"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    investigator_clean_name: Mapped[str] = mapped_column(String, nullable=False, comment="研究者统计主体")
    investigator_name: Mapped[str | None] = mapped_column(String, comment="研究者展示名称")
    institution_clean_name: Mapped[str] = mapped_column(String, nullable=False, comment="机构统计主体")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构展示名称")
    raw_investigator_name_count: Mapped[int | None] = mapped_column(Integer, default=0, comment="原始研究者姓名数量")
    raw_institution_name_count: Mapped[int | None] = mapped_column(Integer, default=0, comment="原始机构名称数量")
    investigator_fallback_name_used: Mapped[int | None] = mapped_column(Integer, default=0, comment="研究者是否使用原始名称兜底(0/1)")
    institution_fallback_name_used: Mapped[int | None] = mapped_column(Integer, default=0, comment="机构是否使用原始名称兜底(0/1)")
    trial_count: Mapped[int | None] = mapped_column(Integer, default=0, comment="试验项目数量")
    principal_trial_count: Mapped[int | None] = mapped_column(Integer, default=0, comment="主要研究者试验项目数量")
    first_public_info_date_min: Mapped[date | None] = mapped_column(FlexibleDate, comment="最早首次公示信息日期")
    first_public_info_date_max: Mapped[date | None] = mapped_column(FlexibleDate, comment="最近首次公示信息日期")
    trial_classification_be_ba_count: Mapped[int] = mapped_column(Integer, default=0, comment="生物等效性试验/生物利用度试验数量")
    trial_classification_safety_effectiveness_count: Mapped[int] = mapped_column(Integer, default=0, comment="安全性和有效性数量")
    trial_classification_pk_pd_count: Mapped[int] = mapped_column(Integer, default=0, comment="药代动力学/药效动力学试验数量")
    trial_classification_safety_count: Mapped[int] = mapped_column(Integer, default=0, comment="安全性数量")
    trial_classification_effectiveness_count: Mapped[int] = mapped_column(Integer, default=0, comment="有效性数量")
    trial_classification_other_count: Mapped[int] = mapped_column(Integer, default=0, comment="其他分类数量")
    trial_phase_1_count: Mapped[int] = mapped_column(Integer, default=0, comment="I期数量")
    trial_phase_2_count: Mapped[int] = mapped_column(Integer, default=0, comment="II期数量")
    trial_phase_3_count: Mapped[int] = mapped_column(Integer, default=0, comment="III期数量")
    trial_phase_4_count: Mapped[int] = mapped_column(Integer, default=0, comment="IV期数量")
    trial_phase_other_bioequivalence_trial_count: Mapped[int] = mapped_column(Integer, default=0, comment="其它说明:生物等效性试验数量")
    trial_phase_other_unspecified_count: Mapped[int] = mapped_column(Integer, default=0, comment="其它说明为空数量")
    trial_phase_other_bioequivalence_count: Mapped[int] = mapped_column(Integer, default=0, comment="其它说明:生物等效性数量")
    trial_phase_other_be_count: Mapped[int] = mapped_column(Integer, default=0, comment="其它说明:BE数量")
    trial_phase_other_be_trial_count: Mapped[int] = mapped_column(Integer, default=0, comment="其它说明:BE试验数量")
    trial_phase_other_1_2_count: Mapped[int] = mapped_column(Integer, default=0, comment="其它说明:I/II期数量")
    trial_phase_other_count: Mapped[int] = mapped_column(Integer, default=0, comment="其他试验分期数量")
    design_type_crossover_count: Mapped[int] = mapped_column(Integer, default=0, comment="交叉设计数量")
    design_type_parallel_count: Mapped[int] = mapped_column(Integer, default=0, comment="平行分组数量")
    design_type_single_arm_count: Mapped[int] = mapped_column(Integer, default=0, comment="单臂试验数量")
    design_type_other_count: Mapped[int] = mapped_column(Integer, default=0, comment="其他设计类型数量")
    trial_scope_domestic_count: Mapped[int] = mapped_column(Integer, default=0, comment="国内试验数量")
    trial_scope_international_count: Mapped[int] = mapped_column(Integer, default=0, comment="国际多中心试验数量")
    trial_scope_unknown_count: Mapped[int] = mapped_column(Integer, default=0, comment="试验范围未填写数量")
    trial_scope_other_count: Mapped[int] = mapped_column(Integer, default=0, comment="其他试验范围数量")
    trial_status_completed_count: Mapped[int] = mapped_column(Integer, default=0, comment="已完成数量")
    trial_status_running_count: Mapped[int] = mapped_column(Integer, default=0, comment="进行中数量")
    trial_status_terminated_count: Mapped[int] = mapped_column(Integer, default=0, comment="主动终止数量")
    trial_status_paused_count: Mapped[int] = mapped_column(Integer, default=0, comment="主动暂停数量")
    trial_status_other_count: Mapped[int] = mapped_column(Integer, default=0, comment="其他试验状态数量")
    calc_version: Mapped[str | None] = mapped_column(String, default="1.0", comment="统计规则版本")

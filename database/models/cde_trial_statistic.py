"""试验统计指标表（与 cde_trials 主表一对一，按 registration_number 唯一） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDETrialStatistic(BaseModel):
    """试验统计指标表（与 cde_trials 主表一对一，按 registration_number 唯一）"""

    __tablename__ = "cde_trial_statistic"
    __table_args__ = (
        Index("idx_cde_trial_statistic_drug_type", "drug_type"),
        Index("idx_cde_trial_statistic_trial_phase", "trial_phase"),
        Index("idx_cde_trial_statistic_trial_status", "trial_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, unique=True, nullable=False, comment="登记号")
    enrollment_completion_rate_domestic: Mapped[float | None] = mapped_column(Float, comment="国内入组完成率(%)")
    enrollment_completion_rate_foreign: Mapped[float | None] = mapped_column(Float, comment="国外入组完成率(%)")
    enrollment_completion_rate_overall: Mapped[float | None] = mapped_column(Float, comment="总体入组完成率(%)")
    domestic_contribution_rate: Mapped[float | None] = mapped_column(Float, comment="国内入组贡献率(%)")
    enrollment_speed_domestic: Mapped[float | None] = mapped_column(Float, comment="国内入组速度(人/天)")
    enrollment_speed_foreign: Mapped[float | None] = mapped_column(Float, comment="国外入组速度(人/天)")
    avg_enrollment_per_center_domestic: Mapped[float | None] = mapped_column(Float, comment="国内平均每中心入组人数")
    avg_enrollment_per_center_foreign: Mapped[float | None] = mapped_column(Float, comment="国外平均每中心入组人数")
    trial_total_duration_days: Mapped[int | None] = mapped_column(Integer, comment="试验总时长(天)")
    startup_time_days: Mapped[int | None] = mapped_column(Integer, comment="启动时间(天)")
    recruitment_period_days: Mapped[int | None] = mapped_column(Integer, comment="招募期(天)")
    followup_period_days: Mapped[int | None] = mapped_column(Integer, comment="随访期(天)")
    trial_phase: Mapped[str | None] = mapped_column(String, comment="试验分期")
    design_type: Mapped[str | None] = mapped_column(String, comment="设计类型")
    randomization: Mapped[str | None] = mapped_column(String, comment="随机化")
    blinding: Mapped[str | None] = mapped_column(String, comment="盲法")
    trial_scope: Mapped[str | None] = mapped_column(String, comment="试验范围")
    has_dmc: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否有数据监察委员会(0/1)")
    has_insurance: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否有受试者保险(0/1)")
    primary_endpoint_count: Mapped[int | None] = mapped_column(Integer, comment="主要终点数量")
    secondary_endpoint_count: Mapped[int | None] = mapped_column(Integer, comment="次要终点数量")
    inclusion_criteria_count: Mapped[int | None] = mapped_column(Integer, comment="入选标准条数")
    exclusion_criteria_count: Mapped[int | None] = mapped_column(Integer, comment="排除标准条数")
    criteria_total_count: Mapped[int | None] = mapped_column(Integer, comment="入排标准总条数")
    gender_requirement: Mapped[str | None] = mapped_column(String, comment="性别要求")
    age_requirement: Mapped[str | None] = mapped_column(String, comment="年龄要求")
    allows_healthy_volunteers: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否允许健康受试者(0/1)")
    participating_center_count: Mapped[int | None] = mapped_column(Integer, comment="参与中心总数")
    domestic_center_count: Mapped[int | None] = mapped_column(Integer, comment="国内中心数")
    foreign_center_count: Mapped[int | None] = mapped_column(Integer, comment="国外中心数")
    pi_count: Mapped[int | None] = mapped_column(Integer, comment="主要研究者人数")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药物类型")
    test_drug_count: Mapped[int | None] = mapped_column(Integer, comment="试验药条数")
    control_drug_count: Mapped[int | None] = mapped_column(Integer, comment="对照药条数")
    is_combined_medication: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否联合用药(0/1)")
    trial_status: Mapped[str | None] = mapped_column(String, comment="试验状态")
    has_results_summary: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否有结果摘要(0/1)")
    is_terminated_early: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否提前终止(0/1)")
    enrollment_efficiency_index: Mapped[float | None] = mapped_column(Float, comment="入组效率指数")
    domestic_contribution_index: Mapped[float | None] = mapped_column(Float, comment="国内贡献指数")
    complexity_index: Mapped[float | None] = mapped_column(Float, comment="复杂度指数")
    calc_version: Mapped[str | None] = mapped_column(String, default="1.0", comment="计算版本")

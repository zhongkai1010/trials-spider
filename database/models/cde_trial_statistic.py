"""试验统计指标表（与 cde_trials 主表一对一，按 registration_number 唯一） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Float, Index, Integer, String

from database import BaseModel


class CDETrialStatistic(BaseModel):
    """试验统计指标表（与 cde_trials 主表一对一，按 registration_number 唯一）"""

    __tablename__ = "cde_trial_statistic"
    __table_args__ = (
        Index("idx_cde_trial_statistic_drug_type", "drug_type"),
        Index("idx_cde_trial_statistic_trial_phase", "trial_phase"),
        Index("idx_cde_trial_statistic_trial_status", "trial_status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, unique=True, nullable=False, comment="登记号")
    enrollment_completion_rate_domestic = Column(Float, comment="国内入组完成率(%)")
    enrollment_completion_rate_foreign = Column(Float, comment="国外入组完成率(%)")
    enrollment_completion_rate_overall = Column(Float, comment="总体入组完成率(%)")
    domestic_contribution_rate = Column(Float, comment="国内入组贡献率(%)")
    enrollment_speed_domestic = Column(Float, comment="国内入组速度(人/天)")
    enrollment_speed_foreign = Column(Float, comment="国外入组速度(人/天)")
    avg_enrollment_per_center_domestic = Column(Float, comment="国内平均每中心入组人数")
    avg_enrollment_per_center_foreign = Column(Float, comment="国外平均每中心入组人数")
    trial_total_duration_days = Column(Integer, comment="试验总时长(天)")
    startup_time_days = Column(Integer, comment="启动时间(天)")
    recruitment_period_days = Column(Integer, comment="招募期(天)")
    followup_period_days = Column(Integer, comment="随访期(天)")
    trial_phase = Column(String, comment="试验分期")
    design_type = Column(String, comment="设计类型")
    randomization = Column(String, comment="随机化")
    blinding = Column(String, comment="盲法")
    trial_scope = Column(String, comment="试验范围")
    has_dmc = Column(Integer, default=0, comment="是否有数据监察委员会(0/1)")
    has_insurance = Column(Integer, default=0, comment="是否有受试者保险(0/1)")
    primary_endpoint_count = Column(Integer, comment="主要终点数量")
    secondary_endpoint_count = Column(Integer, comment="次要终点数量")
    inclusion_criteria_count = Column(Integer, comment="入选标准条数")
    exclusion_criteria_count = Column(Integer, comment="排除标准条数")
    criteria_total_count = Column(Integer, comment="入排标准总条数")
    gender_requirement = Column(String, comment="性别要求")
    age_requirement = Column(String, comment="年龄要求")
    allows_healthy_volunteers = Column(Integer, default=0, comment="是否允许健康受试者(0/1)")
    participating_center_count = Column(Integer, comment="参与中心总数")
    domestic_center_count = Column(Integer, comment="国内中心数")
    foreign_center_count = Column(Integer, comment="国外中心数")
    pi_count = Column(Integer, comment="主要研究者人数")
    drug_type = Column(String, comment="药物类型")
    test_drug_count = Column(Integer, comment="试验药条数")
    control_drug_count = Column(Integer, comment="对照药条数")
    is_combined_medication = Column(Integer, default=0, comment="是否联合用药(0/1)")
    trial_status = Column(String, comment="试验状态")
    has_results_summary = Column(Integer, default=0, comment="是否有结果摘要(0/1)")
    is_terminated_early = Column(Integer, default=0, comment="是否提前终止(0/1)")
    enrollment_efficiency_index = Column(Float, comment="入组效率指数")
    domestic_contribution_index = Column(Float, comment="国内贡献指数")
    complexity_index = Column(Float, comment="复杂度指数")
    calc_version = Column(String, default="1.0", comment="计算版本")

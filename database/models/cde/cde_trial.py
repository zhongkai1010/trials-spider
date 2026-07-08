"""临床试验主表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDETrial(BaseModel):
    """临床试验主表"""

    __tablename__ = "cde_trial"
    __table_args__ = (
        Index("idx_cde_trial_delete_status", "delete_status"),
        Index("idx_cde_trial_first_public_info_date", "first_public_info_date"),
        Index("idx_cde_trial_is_parsed", "is_parsed"),
        Index("idx_cde_trial_registration_number", "registration_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, unique=True, nullable=False, comment="登记号")
    first_public_info_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="首次公示信息日期")
    related_registration_number: Mapped[str | None] = mapped_column(String, comment="相关登记号")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药物名称")
    former_name: Mapped[str | None] = mapped_column(String, comment="曾用名")
    drug_type: Mapped[str | None] = mapped_column(String, comment="药物类型")
    acceptance_number: Mapped[str | None] = mapped_column(String, comment="受理号/备案号")
    indication: Mapped[str | None] = mapped_column(Text, comment="适应症")
    professional_title: Mapped[str | None] = mapped_column(String, comment="试验专业题目")
    popular_title: Mapped[str | None] = mapped_column(String, comment="试验通俗题目")
    trial_protocol_number: Mapped[str | None] = mapped_column(String, comment="试验方案编号")
    latest_protocol_version: Mapped[str | None] = mapped_column(String, comment="方案最新版本号")
    version_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="版本日期")
    combined_medication: Mapped[str | None] = mapped_column(String, comment="是否联合用药")
    applicant_name: Mapped[str | None] = mapped_column(String, comment="申请人名称")
    contact_name: Mapped[str | None] = mapped_column(String, comment="联系人姓名")
    contact_landline: Mapped[str | None] = mapped_column(String, comment="联系人座机")
    contact_mobile: Mapped[str | None] = mapped_column(String, comment="联系人手机")
    contact_email: Mapped[str | None] = mapped_column(String, comment="联系人邮箱")
    contact_address: Mapped[str | None] = mapped_column(String, comment="联系人地址")
    contact_zip_code: Mapped[str | None] = mapped_column(String, comment="联系人邮编")
    trial_purpose: Mapped[str | None] = mapped_column(Text, comment="试验目的")
    trial_classification: Mapped[str | None] = mapped_column(String, comment="试验分类")
    trial_phase: Mapped[str | None] = mapped_column(String, comment="试验分期")
    design_type: Mapped[str | None] = mapped_column(String, comment="设计类型")
    randomization: Mapped[str | None] = mapped_column(String, comment="随机化")
    blinding: Mapped[str | None] = mapped_column(String, comment="盲法")
    trial_scope: Mapped[str | None] = mapped_column(String, comment="试验范围")
    age: Mapped[str | None] = mapped_column(String, comment="年龄要求")
    gender: Mapped[str | None] = mapped_column(String, comment="性别要求")
    healthy_volunteers: Mapped[str | None] = mapped_column(String, comment="健康受试者")
    inclusion_criteria: Mapped[str | None] = mapped_column(Text, comment="入选标准")
    exclusion_criteria: Mapped[str | None] = mapped_column(Text, comment="排除标准")
    test_drug: Mapped[str | None] = mapped_column(Text, comment="试验药")
    control_drug: Mapped[str | None] = mapped_column(Text, comment="对照药")
    primary_endpoints: Mapped[str | None] = mapped_column(Text, comment="主要终点指标")
    secondary_endpoints: Mapped[str | None] = mapped_column(Text, comment="次要终点指标")
    data_monitoring_committee: Mapped[str | None] = mapped_column(String, comment="数据监察委员会")
    insurance_for_subjects: Mapped[str | None] = mapped_column(String, comment="受试者保险")
    principal_investigator_info: Mapped[str | None] = mapped_column(Text, comment="主要研究者信息")
    participating_institutions_info: Mapped[str | None] = mapped_column(Text, comment="参加机构信息")
    ethics_committee_info: Mapped[str | None] = mapped_column(Text, comment="伦理委员会信息")
    trial_status: Mapped[str | None] = mapped_column(String, comment="试验状态")
    trial_status_desc: Mapped[str | None] = mapped_column(String, comment="试验状态说明")
    target_enrollment_domestic: Mapped[int | None] = mapped_column(Integer, comment="目标入组人数（国内）")
    target_enrollment_foreign: Mapped[int | None] = mapped_column(Integer, comment="目标入组人数（国外）")
    current_enrollment_domestic: Mapped[int | None] = mapped_column(Integer, comment="当前入组人数（国内）")
    current_enrollment_foreign: Mapped[int | None] = mapped_column(Integer, comment="当前入组人数（国外）")
    total_actual_enrollment_domestic: Mapped[int | None] = mapped_column(Integer, comment="实际入组总人数（国内）")
    total_actual_enrollment_foreign: Mapped[int | None] = mapped_column(Integer, comment="实际入组总人数（国外）")
    target_enrollment: Mapped[str | None] = mapped_column(String, comment="目标入组（文本汇总）")
    current_enrollment: Mapped[str | None] = mapped_column(String, comment="当前入组（文本汇总）")
    total_actual_enrollment: Mapped[str | None] = mapped_column(String, comment="实际入组（文本汇总）")
    first_consent_date_domestic: Mapped[date | None] = mapped_column(FlexibleDate, comment="首例知情同意日期（国内）")
    first_consent_date_foreign: Mapped[date | None] = mapped_column(FlexibleDate, comment="首例知情同意日期（国外）")
    first_enrollment_date_domestic: Mapped[date | None] = mapped_column(FlexibleDate, comment="首例入组日期（国内）")
    first_enrollment_date_foreign: Mapped[date | None] = mapped_column(FlexibleDate, comment="首例入组日期（国外）")
    completion_date_domestic: Mapped[date | None] = mapped_column(FlexibleDate, comment="完成日期（国内）")
    completion_date_foreign: Mapped[date | None] = mapped_column(FlexibleDate, comment="完成日期（国外）")
    clinical_trial_results_summary: Mapped[str | None] = mapped_column(Text, comment="临床试验结果摘要")
    is_parsed: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否已解析（0/1）")
    delete_status: Mapped[int | None] = mapped_column(Integer, default=0, comment="删除标记（0 正常）")

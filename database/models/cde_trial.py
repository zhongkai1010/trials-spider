"""临床试验主表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CDETrial(BaseModel):
    """临床试验主表"""

    __tablename__ = "cde_trial"
    __table_args__ = (
        Index("idx_cde_trial_delete_status", "delete_status"),
        Index("idx_cde_trial_is_parsed", "is_parsed"),
        Index("idx_cde_trial_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, unique=True, nullable=False, comment="登记号")
    first_public_info_date = Column(String, comment="首次公示信息日期")
    related_registration_number = Column(String, comment="相关登记号")
    drug_name = Column(String, comment="药物名称")
    former_name = Column(String, comment="曾用名")
    drug_type = Column(String, comment="药物类型")
    acceptance_number = Column(String, comment="受理号/备案号")
    indication = Column(Text, comment="适应症")
    professional_title = Column(String, comment="试验专业题目")
    popular_title = Column(String, comment="试验通俗题目")
    trial_protocol_number = Column(String, comment="试验方案编号")
    latest_protocol_version = Column(String, comment="方案最新版本号")
    version_date = Column(String, comment="版本日期")
    combined_medication = Column(String, comment="是否联合用药")
    applicant_name = Column(String, comment="申请人名称")
    contact_name = Column(String, comment="联系人姓名")
    contact_landline = Column(String, comment="联系人座机")
    contact_mobile = Column(String, comment="联系人手机")
    contact_email = Column(String, comment="联系人邮箱")
    contact_address = Column(String, comment="联系人地址")
    contact_zip_code = Column(String, comment="联系人邮编")
    trial_purpose = Column(Text, comment="试验目的")
    trial_classification = Column(String, comment="试验分类")
    trial_phase = Column(String, comment="试验分期")
    design_type = Column(String, comment="设计类型")
    randomization = Column(String, comment="随机化")
    blinding = Column(String, comment="盲法")
    trial_scope = Column(String, comment="试验范围")
    age = Column(String, comment="年龄要求")
    gender = Column(String, comment="性别要求")
    healthy_volunteers = Column(String, comment="健康受试者")
    inclusion_criteria = Column(Text, comment="入选标准")
    exclusion_criteria = Column(Text, comment="排除标准")
    test_drug = Column(Text, comment="试验药")
    control_drug = Column(Text, comment="对照药")
    primary_endpoints = Column(Text, comment="主要终点指标")
    secondary_endpoints = Column(Text, comment="次要终点指标")
    data_monitoring_committee = Column(String, comment="数据监察委员会")
    insurance_for_subjects = Column(String, comment="受试者保险")
    principal_investigator_info = Column(Text, comment="主要研究者信息")
    participating_institutions_info = Column(Text, comment="参加机构信息")
    ethics_committee_info = Column(Text, comment="伦理委员会信息")
    trial_status = Column(String, comment="试验状态")
    trial_status_desc = Column(String, comment="试验状态说明")
    target_enrollment_domestic = Column(Integer, comment="目标入组人数（国内）")
    target_enrollment_foreign = Column(Integer, comment="目标入组人数（国外）")
    current_enrollment_domestic = Column(Integer, comment="当前入组人数（国内）")
    current_enrollment_foreign = Column(Integer, comment="当前入组人数（国外）")
    total_actual_enrollment_domestic = Column(Integer, comment="实际入组总人数（国内）")
    total_actual_enrollment_foreign = Column(Integer, comment="实际入组总人数（国外）")
    target_enrollment = Column(String, comment="目标入组（文本汇总）")
    current_enrollment = Column(String, comment="当前入组（文本汇总）")
    total_actual_enrollment = Column(String, comment="实际入组（文本汇总）")
    first_consent_date_domestic = Column(String, comment="首例知情同意日期（国内）")
    first_consent_date_foreign = Column(String, comment="首例知情同意日期（国外）")
    first_enrollment_date_domestic = Column(String, comment="首例入组日期（国内）")
    first_enrollment_date_foreign = Column(String, comment="首例入组日期（国外）")
    completion_date_domestic = Column(String, comment="完成日期（国内）")
    completion_date_foreign = Column(String, comment="完成日期（国外）")
    clinical_trial_results_summary = Column(Text, comment="临床试验结果摘要")
    is_parsed = Column(Integer, default=0, comment="是否已解析（0/1）")
    delete_status = Column(Integer, default=0, comment="删除标记（0 正常）")

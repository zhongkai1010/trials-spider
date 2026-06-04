"""CDE 临床试验 (cde_trial) ORM 模型

基于 ``apps/cde_trial/database/db.py`` 建表 SQL 生成。
"""

from __future__ import annotations

from sqlalchemy import Column, Float, Index, Integer, String, Text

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


class CDETrialChangeLog(BaseModel):
    """临床试验变更日志表"""

    __tablename__ = "cde_trial_change_log"
    __table_args__ = (
        Index("idx_cde_trial_change_log_unique", "registration_number", "source_date", "compare_date", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    source_date = Column(String, nullable=False, comment="源快照日期")
    compare_date = Column(String, nullable=False, comment="对比快照日期")
    related_registration_number_old = Column(String, comment="关联登记号(变更前)")
    related_registration_number_new = Column(String, comment="关联登记号(变更后)")
    former_name_old = Column(String, comment="曾用名(变更前)")
    former_name_new = Column(String, comment="曾用名(变更后)")
    popular_title_old = Column(String, comment="通俗题目(变更前)")
    popular_title_new = Column(String, comment="通俗题目(变更后)")
    trial_protocol_dup_reason_old = Column(String, comment="试验方案重复理由(变更前)")
    trial_protocol_dup_reason_new = Column(String, comment="试验方案重复理由(变更后)")
    latest_protocol_version_old = Column(String, comment="最新方案版本号(变更前)")
    latest_protocol_version_new = Column(String, comment="最新方案版本号(变更后)")
    version_date_old = Column(String, comment="版本日期(变更前)")
    version_date_new = Column(String, comment="版本日期(变更后)")
    contact_name_old = Column(String, comment="联系人姓名(变更前)")
    contact_name_new = Column(String, comment="联系人姓名(变更后)")
    contact_landline_old = Column(String, comment="联系人座机(变更前)")
    contact_landline_new = Column(String, comment="联系人座机(变更后)")
    contact_mobile_old = Column(String, comment="联系人手机(变更前)")
    contact_mobile_new = Column(String, comment="联系人手机(变更后)")
    contact_email_old = Column(String, comment="联系人邮箱(变更前)")
    contact_email_new = Column(String, comment="联系人邮箱(变更后)")
    contact_address_old = Column(String, comment="联系人地址(变更前)")
    contact_address_new = Column(String, comment="联系人地址(变更后)")
    contact_zip_code_old = Column(String, comment="联系人邮编(变更前)")
    contact_zip_code_new = Column(String, comment="联系人邮编(变更后)")
    funding_source_old = Column(String, comment="经费来源(变更前)")
    funding_source_new = Column(String, comment="经费来源(变更后)")
    inclusion_criteria_old = Column(Text, comment="入选标准(变更前)")
    inclusion_criteria_new = Column(Text, comment="入选标准(变更后)")
    exclusion_criteria_old = Column(Text, comment="排除标准(变更前)")
    exclusion_criteria_new = Column(Text, comment="排除标准(变更后)")
    insurance_for_subjects_old = Column(String, comment="受试者保险(变更前)")
    insurance_for_subjects_new = Column(String, comment="受试者保险(变更后)")
    principal_investigator_info_old = Column(Text, comment="主要研究者信息(变更前)")
    principal_investigator_info_new = Column(Text, comment="主要研究者信息(变更后)")
    participating_institutions_info_old = Column(Text, comment="参加机构信息(变更前)")
    participating_institutions_info_new = Column(Text, comment="参加机构信息(变更后)")
    trial_status_old = Column(String, comment="试验状态(变更前)")
    trial_status_new = Column(String, comment="试验状态(变更后)")
    current_enrollment_domestic_old = Column(Integer, comment="国内当前入组人数(变更前)")
    current_enrollment_domestic_new = Column(Integer, comment="国内当前入组人数(变更后)")
    current_enrollment_foreign_old = Column(Integer, comment="国际当前入组人数(变更前)")
    current_enrollment_foreign_new = Column(Integer, comment="国际当前入组人数(变更后)")


class CDETrialInstitution(BaseModel):
    """参与机构明细表"""

    __tablename__ = "cde_trial_institution"
    __table_args__ = (
        Index("idx_cde_trial_institution_institution_name", "institution_name"),
        Index("idx_cde_trial_institution_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, comment="机构名称")
    country_or_region = Column(String, comment="国家或地区")
    province = Column(String, comment="省（州）")
    city = Column(String, comment="市")
    postal_address = Column(String, comment="通讯地址")
    is_lead_unit = Column(Integer, default=0, comment="是否组长单位（0/1）")


class CDETrialInvestigator(BaseModel):
    """研究者明细表"""

    __tablename__ = "cde_trial_investigator"
    __table_args__ = (
        Index("idx_cde_trial_investigator_institution_name", "institution_name"),
        Index("idx_cde_trial_investigator_name", "name"),
        Index("idx_cde_trial_investigator_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, nullable=False, comment="所属机构名称")
    name = Column(String, comment="研究者姓名")
    degree = Column(String, comment="学位")
    professional_title = Column(String, comment="职称")
    phone = Column(String, comment="电话")
    email = Column(String, comment="邮箱")
    postal_address = Column(String, comment="通讯地址")
    postal_code = Column(String, comment="邮编")
    country_or_region = Column(String, comment="国家或地区")
    province = Column(String, comment="省（州）")
    city = Column(String, comment="市")
    is_principal_investigator = Column(Integer, nullable=False, default=0, comment="是否主要研究者（0/1）")


class CDETrialSponsor(BaseModel):
    """申办方明细表"""

    __tablename__ = "cde_trial_sponsor"
    __table_args__ = (
        Index("idx_cde_trial_sponsor_institution_name", "institution_name"),
        Index("idx_cde_trial_sponsor_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    institution_name = Column(String, nullable=False, comment="申办方/机构名称")
    contact_name = Column(String, comment="联系人姓名")
    contact_landline = Column(String, comment="联系人座机")
    contact_mobile = Column(String, comment="联系人手机")
    contact_email = Column(String, comment="联系人邮箱")
    contact_postal_address = Column(String, comment="联系人通讯地址")
    contact_postal_code = Column(String, comment="联系人邮编")


class CDETrialDrug(BaseModel):
    """试验药物明细表（与 cde_trials 主表一对多）"""

    __tablename__ = "cde_trial_drug"
    __table_args__ = (
        Index("idx_cde_trial_drug_drug_name", "drug_name"),
        Index("idx_cde_trial_drug_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    drug_name = Column(String, comment="药物名称")
    drug_type = Column(String, comment="药物类型")
    indication = Column(String, comment="适应症")
    generic_name_cn = Column(String, comment="中文通用名")
    generic_name_en = Column(String, comment="英文通用名")
    product_name = Column(String, comment="商品名称")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    dosage_usage = Column(String, comment="用法用量")
    treatment_duration = Column(String, comment="用药时程")


class CDETrialEthic(BaseModel):
    """伦理委员会审查信息明细表（与 cde_trials 主表一对多）"""

    __tablename__ = "cde_trial_ethic"
    __table_args__ = (
        Index("idx_cde_trial_ethic_name", "name"),
        Index("idx_cde_trial_ethic_registration_number", "registration_number"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="登记号")
    name = Column(String, comment="伦理委员会名称")
    review_conclusion = Column(String, comment="审查结论")
    approval_date = Column(String, comment="批准日期")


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

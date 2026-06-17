"""ChiCTR 变更详情表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CTRTrialChangeDetail(BaseModel):
    """ChiCTR 变更详情表"""

    __tablename__ = "ctr_trial_change_detail"
    __table_args__ = (
        Index("idx_ctr_trial_change_detail_last_refreshed_date", "last_refreshed_date"),
        Index("idx_ctr_trial_change_detail_registration_date", "registration_date"),
        Index("idx_ctr_trial_change_detail_registration_number", "registration_number"),
        Index(
            "idx_ctr_trial_change_detail_reg_no_refresh",
            "registration_number",
            "last_refreshed_date",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, nullable=False, comment="注册号")
    last_refreshed_date = Column(String, comment="最后刷新日期")
    registration_date = Column(String, comment="注册日期")
    registration_status = Column(String, comment="注册状态(中文)")
    registration_status_en = Column(String, comment="注册状态(英文)")
    public_title = Column(String, comment="公开标题(中文)")
    public_title_en = Column(String, comment="公开标题(英文)")
    english_acronym = Column(String, comment="英文缩写(中文)")
    english_acronym_en = Column(String, comment="英文缩写(英文)")
    scientific_title = Column(String, comment="科学标题(中文)")
    scientific_title_en = Column(String, comment="科学标题(英文)")
    study_subject_id = Column(String, comment="研究受试者ID")
    applicant = Column(String, comment="申请人(中文)")
    applicant_en = Column(String, comment="申请人(英文)")
    study_leader = Column(String, comment="研究负责人(中文)")
    study_leader_en = Column(String, comment="研究负责人(英文)")
    applicant_phone = Column(String, comment="申请人电话")
    study_leader_phone = Column(String, comment="研究负责人电话")
    applicant_fax = Column(String, comment="申请人传真")
    study_leader_fax = Column(String, comment="研究负责人传真")
    applicant_email = Column(String, comment="申请人邮箱")
    study_leader_email = Column(String, comment="研究负责人邮箱")
    applicant_website = Column(String, comment="申请人网站")
    study_leader_website = Column(String, comment="研究负责人网站")
    applicant_address = Column(String, comment="申请人地址(中文)")
    applicant_address_en = Column(String, comment="申请人地址(英文)")
    study_leader_address = Column(String, comment="研究负责人地址(中文)")
    study_leader_address_en = Column(String, comment="研究负责人地址(英文)")
    applicant_postcode = Column(String, comment="申请人邮编")
    study_leader_postcode = Column(String, comment="研究负责人邮编")
    applicant_institution = Column(String, comment="申请人单位(中文)")
    applicant_institution_en = Column(String, comment="申请人单位(英文)")
    leader_affiliation = Column(String, comment="负责人所属单位(中文)")
    leader_affiliation_en = Column(String, comment="负责人所属单位(英文)")
    ethic_committee_approved = Column(String, comment="伦理委员会批准(中文)")
    ethic_committee_approved_en = Column(String, comment="伦理委员会批准(英文)")
    ethic_committee_no = Column(String, comment="伦理委员会批件号")
    ethic_committee_file = Column(String, comment="伦理委员会批件文件")
    ethic_committee_name = Column(String, comment="伦理委员会名称(中文)")
    ethic_committee_name_en = Column(String, comment="伦理委员会名称(英文)")
    ethic_committee_approval_date = Column(String, comment="伦理委员会批准日期")
    ethic_committee_contact_name = Column(String, comment="伦理委员会联系人(中文)")
    ethic_committee_contact_name_en = Column(String, comment="伦理委员会联系人(英文)")
    ethic_committee_contact_address = Column(String, comment="伦理委员会联系地址(中文)")
    ethic_committee_contact_address_en = Column(String, comment="伦理委员会联系地址(英文)")
    ethic_committee_contact_phone = Column(String, comment="伦理委员会联系电话")
    ethic_committee_contact_email = Column(String, comment="伦理委员会联系邮箱")
    primary_sponsor = Column(String, comment="主要申办方(中文)")
    primary_sponsor_en = Column(String, comment="主要申办方(英文)")
    primary_sponsor_address = Column(String, comment="主要申办方地址(中文)")
    primary_sponsor_address_en = Column(String, comment="主要申办方地址(英文)")
    secondary_sponsor = Column(String, comment="副申办方")
    funding_source = Column(String, comment="资金来源(中文)")
    funding_source_en = Column(String, comment="资金来源(英文)")
    target_disease = Column(String, comment="目标疾病(中文)")
    target_disease_en = Column(String, comment="目标疾病(英文)")
    target_disease_code = Column(String, comment="目标疾病代码(中文)")
    target_disease_code_en = Column(String, comment="目标疾病代码(英文)")
    study_type = Column(String, comment="研究类型(中文)")
    study_type_en = Column(String, comment="研究类型(英文)")
    study_phase = Column(String, comment="研究分期(中文)")
    study_phase_en = Column(String, comment="研究分期(英文)")
    study_design = Column(Text, comment="研究设计(中文)")
    study_design_en = Column(Text, comment="研究设计(英文)")
    study_objectives = Column(Text, comment="研究目标(中文)")
    study_objectives_en = Column(Text, comment="研究目标(英文)")
    treatment_description = Column(Text, comment="治疗说明(中文)")
    treatment_description_en = Column(Text, comment="治疗说明(英文)")
    inclusion_criteria = Column(Text, comment="纳入标准(中文)")
    inclusion_criteria_en = Column(Text, comment="纳入标准(英文)")
    exclusion_criteria = Column(Text, comment="排除标准(中文)")
    exclusion_criteria_en = Column(Text, comment="排除标准(英文)")
    study_execution_start_time = Column(String, comment="研究执行开始时间")
    study_execution_end_time = Column(String, comment="研究执行结束时间")
    recruiting_start_time = Column(String, comment="招募开始时间")
    recruiting_end_time = Column(String, comment="招募结束时间")
    interventions = Column(Text, comment="干预措施")
    recruitment_locations = Column(Text, comment="招募地点")
    outcomes = Column(Text, comment="结局指标")
    sample_collection = Column(Text, comment="样本采集")
    recruiting_status = Column(String, comment="招募状态(中文)")
    recruiting_status_en = Column(String, comment="招募状态(英文)")
    participant_age = Column(String, comment="参与者年龄")
    gender = Column(String, comment="性别")
    randomization_method = Column(String, comment="随机化方法(中文)")
    randomization_method_en = Column(String, comment="随机化方法(英文)")
    result_publication = Column(String, comment="结果发表")
    blinding = Column(String, comment="盲法(中文)")
    blinding_en = Column(String, comment="盲法(英文)")
    final_results = Column(Text, comment="最终结果(中文)")
    final_results_en = Column(Text, comment="最终结果(英文)")
    ipd_sharing = Column(String, comment="IPD共享(中文)")
    ipd_sharing_method = Column(String, comment="IPD共享方式(中文)")
    ipd_sharing_method_en = Column(String, comment="IPD共享方式(英文)")
    data_management = Column(String, comment="数据管理(中文)")
    data_management_en = Column(String, comment="数据管理(英文)")
    safety_committee = Column(String, comment="安全委员会(中文)")
    safety_committee_en = Column(String, comment="安全委员会(英文)")

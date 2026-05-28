"""CDE 药品审评 (cde) ORM 模型

基于 ``apps/cde/database/db.py`` 建表 SQL 生成。
"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from databse import BaseModel


class CDEAccept(BaseModel):
    """受理品种表"""

    __tablename__ = "cde_accept"
    __table_args__ = (
        Index("idx_cde_accept_accept_id", "accept_id"),
        Index("uq_cde_accept_acceptid_code", "acceptid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    accept_id = Column(String, comment="受理号")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    application_type = Column(String, comment="申请类型")
    registration_class = Column(String, comment="注册分类")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")


class CDEAcceptReview(BaseModel):
    """审评进度表"""

    __tablename__ = "cde_accept_review"
    __table_args__ = (
        Index("idx_cde_accept_review_accept_id", "accept_id"),
        Index("idx_cde_accept_review_acceptance_date", "acceptance_date"),
        Index("idx_cde_accept_review_application_type", "application_type"),
        Index("idx_cde_accept_review_company_name", "company_name"),
        Index("idx_cde_accept_review_created_at", "created_at"),
        Index("idx_cde_accept_review_drug_name", "drug_name"),
        Index("idx_cde_accept_review_drug_type", "drug_type"),
        Index("idx_cde_accept_review_is_sync", "is_sync"),
        Index("idx_cde_accept_review_registration_class", "registration_class"),
        Index("idx_cde_accept_review_updated_at", "updated_at"),
        Index("uq_cde_accept_review_acceptid_code", "acceptid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    accept_id = Column(String, comment="受理号")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    application_type = Column(String, comment="申请类型")
    registration_class = Column(String, comment="注册分类")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")


class CDEReviewNew(BaseModel):
    """新报品种公示表"""

    __tablename__ = "cde_review_new"
    __table_args__ = (
        Index("idx_cde_review_new_category", "category"),
        Index("idx_cde_review_new_center_entry_time", "center_entry_time"),
        Index("idx_cde_review_new_drug_name", "drug_name"),
        Index("idx_cde_review_new_is_sync", "is_sync"),
        Index("idx_cde_review_new_publicity_type", "publicity_type"),
        Index("idx_cde_review_new_review_status", "review_status"),
        Index("idx_cde_review_new_review_task_class", "review_task_class"),
        Index("uq_cde_review_new_accept_id", "accept_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    center_entry_time = Column(String, comment="进入中心时间")
    review_status = Column(String, comment="审评状态")
    pharmacology_toxicology = Column(String, comment="药理毒理")
    clinical = Column(String, comment="临床")
    pharmacy = Column(String, comment="药学")
    statistics = Column(String, comment="统计")
    clinical_pharmacology = Column(String, comment="临床药理")
    compliance = Column(String, comment="合规")
    remark = Column(String, comment="备注")
    publicity_type = Column(String, comment="公示类型")
    review_task_class = Column(String, comment="审评任务分类")
    category = Column(String, comment="类别")


class CDEReviewSupplement(BaseModel):
    """补充申请公示表"""

    __tablename__ = "cde_review_supplement"
    __table_args__ = (
        Index("idx_cde_review_supplement_clinical", "clinical"),
        Index("idx_cde_review_supplement_clinical_pharmacology", "clinical_pharmacology"),
        Index("idx_cde_review_supplement_compliance", "compliance"),
        Index("idx_cde_review_supplement_created_at", "created_at"),
        Index("idx_cde_review_supplement_drug_name", "drug_name"),
        Index("idx_cde_review_supplement_is_sync", "is_sync"),
        Index("idx_cde_review_supplement_pharmacology_toxicology", "pharmacology_toxicology"),
        Index("idx_cde_review_supplement_pharmacy", "pharmacy"),
        Index("idx_cde_review_supplement_publicity_type", "publicity_type"),
        Index("idx_cde_review_supplement_remark", "remark"),
        Index("idx_cde_review_supplement_review_branch", "review_branch"),
        Index("idx_cde_review_supplement_review_department", "review_department"),
        Index("idx_cde_review_supplement_review_status", "review_status"),
        Index("idx_cde_review_supplement_statistics", "statistics"),
        Index("idx_cde_review_supplement_task_start_time", "task_start_time"),
        Index("idx_cde_review_supplement_type", "type"),
        Index("idx_cde_review_supplement_updated_at", "updated_at"),
        Index("uq_cde_review_supplement_accept_id", "accept_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    company_name = Column(String, comment="企业名称")
    acceptance_date = Column(String, comment="承办日期")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    task_start_time = Column(String, comment="任务启动时间")
    review_status = Column(String, comment="审评状态")
    pharmacology_toxicology = Column(String, comment="药理毒理")
    clinical = Column(String, comment="临床")
    pharmacy = Column(String, comment="药学")
    statistics = Column(String, comment="统计")
    clinical_pharmacology = Column(String, comment="临床药理")
    compliance = Column(String, comment="合规")
    remark = Column(String, comment="备注")
    publicity_type = Column(String, comment="公示类型")
    review_department = Column(String, comment="审评部")
    review_branch = Column(String, comment="综合/专业")
    type = Column(String, comment="类型")


class CDEReviewDirect(BaseModel):
    """直接审批公示表"""

    __tablename__ = "cde_review_direct"
    __table_args__ = (
        Index("idx_cde_review_direct_acceptance_date", "acceptance_date"),
        Index("idx_cde_review_direct_created_at", "created_at"),
        Index("idx_cde_review_direct_drug_name", "drug_name"),
        Index("idx_cde_review_direct_drug_type", "drug_type"),
        Index("idx_cde_review_direct_is_sync", "is_sync"),
        Index("idx_cde_review_direct_publicity_type", "publicity_type"),
        Index("idx_cde_review_direct_updated_at", "updated_at"),
        Index("uq_cde_review_direct_accept_id", "accept_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    company_name = Column(String, comment="企业名称")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    acceptance_date = Column(String, comment="承办日期")
    publicity_type = Column(String, comment="公示类型")


class CDECommunication(BaseModel):
    """沟通交流表"""

    __tablename__ = "cde_communication"
    __table_args__ = (
        Index("idx_cde_communication_applicant_unit", "applicant_unit"),
        Index("idx_cde_communication_created_at", "created_at"),
        Index("idx_cde_communication_current_status", "current_status"),
        Index("idx_cde_communication_is_sync", "is_sync"),
        Index("idx_cde_communication_meeting_type", "meeting_type"),
        Index("idx_cde_communication_received_time", "received_time"),
        Index("idx_cde_communication_updated_at", "updated_at"),
        Index("uq_cde_communication_application_number", "application_number", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    application_number = Column(String, comment="申请编号")
    applicant_unit = Column(String, comment="申请单位")
    meeting_type = Column(String, comment="会议类型")
    received_time = Column(String, comment="收到时间")
    current_status = Column(String, comment="当前状态")


class CDEPriority(BaseModel):
    """优先审评表"""

    __tablename__ = "cde_priority"
    __table_args__ = (
        Index("idx_cde_priority_accept_id", "accept_id"),
        Index("idx_cde_priority_acceptance_date", "acceptance_date"),
        Index("idx_cde_priority_acceptid_code", "acceptid_code"),
        Index("idx_cde_priority_application_date", "application_date"),
        Index("idx_cde_priority_created_at", "created_at"),
        Index("idx_cde_priority_dosage_form", "dosage_form"),
        Index("idx_cde_priority_drug_name", "drug_name"),
        Index("idx_cde_priority_indication", "indication"),
        Index("idx_cde_priority_is_rare_disease", "is_rare_disease"),
        Index("idx_cde_priority_is_sync", "is_sync"),
        Index("idx_cde_priority_paid_code", "paid_code"),
        Index("idx_cde_priority_publicity_date", "publicity_date"),
        Index("idx_cde_priority_reason", "reason"),
        Index("idx_cde_priority_registrant", "registrant"),
        Index("idx_cde_priority_specification", "specification"),
        Index("idx_cde_priority_status", "status"),
        Index("idx_cde_priority_updated_at", "updated_at"),
        Index("uq_cde_priority_prid_code", "prid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    registrant = Column(String, comment="注册申请人")
    acceptance_date = Column(String, comment="承办日期")
    application_date = Column(String, comment="申请日期")
    publicity_date = Column(String, comment="公示日期")
    status = Column(String, comment="状态")
    is_rare_disease = Column(String, comment="是否罕见病药物")
    dosage_form = Column(String, comment="剂型")
    specification = Column(String, comment="规格")
    indication = Column(Text, comment="适应症")
    reason = Column(Text, comment="优先审评理由")
    paid_code = Column(String, comment="PAID 编码")
    prid_code = Column(String, comment="PRID 编码")
    acceptid_code = Column(String, comment="受理侧编码")


class CDEBreakthrough(BaseModel):
    """突破性治疗表"""

    __tablename__ = "cde_breakthrough"
    __table_args__ = (
        Index("idx_cde_breakthrough_accept_id", "accept_id"),
        Index("idx_cde_breakthrough_acceptid_code", "acceptid_code"),
        Index("idx_cde_breakthrough_application_date", "application_date"),
        Index("idx_cde_breakthrough_bcaid_code", "bcaid_code"),
        Index("idx_cde_breakthrough_created_at", "created_at"),
        Index("idx_cde_breakthrough_drug_name", "drug_name"),
        Index("idx_cde_breakthrough_indication", "indication"),
        Index("idx_cde_breakthrough_is_rare_disease", "is_rare_disease"),
        Index("idx_cde_breakthrough_is_sync", "is_sync"),
        Index("idx_cde_breakthrough_publicity_date", "publicity_date"),
        Index("idx_cde_breakthrough_publicity_deadline", "publicity_deadline"),
        Index("idx_cde_breakthrough_reason", "reason"),
        Index("idx_cde_breakthrough_registrant", "registrant"),
        Index("idx_cde_breakthrough_updated_at", "updated_at"),
        Index("uq_cde_breakthrough_bcnid_code", "bcnid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    registrant = Column(String, comment="注册申请人")
    application_date = Column(String, comment="申请日期")
    publicity_date = Column(String, comment="公示日期")
    publicity_deadline = Column(String, comment="公示截止日期")
    is_rare_disease = Column(String, comment="是否罕见病药物")
    indication = Column(Text, comment="适应症")
    reason = Column(Text, comment="拟纳入理由")
    acceptid_code = Column(String, comment="受理侧编码")
    bcaid_code = Column(String, comment="BCAID 编码")
    bcnid_code = Column(String, comment="BCNID 编码")


class CDEProblem(BaseModel):
    """共性问题公示表"""

    __tablename__ = "cde_problem"
    __table_args__ = (
        Index("idx_cde_problem_problem_type", "problem_type"),
        Index("idx_cde_problem_publish_time", "publish_time"),
        Index("uq_cde_problem_id_code", "id_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    id_code = Column(String, comment="条目编码")
    problem_type = Column(String, comment="类型")
    answer_content = Column(Text, comment="回答内容")
    problem_content = Column(Text, comment="问题内容")
    publish_time = Column(String, comment="公示时间")


class CDEDefault(BaseModel):
    """临床试验默示许可表"""

    __tablename__ = "cde_default"
    __table_args__ = (
        Index("idx_cde_default_accept_id", "accept_id"),
        Index("idx_cde_default_applicant_name", "applicant_name"),
        Index("idx_cde_default_drug_name", "drug_name"),
        Index("idx_cde_default_indication", "indication"),
        Index("idx_cde_default_registration_class", "registration_class"),
        Index("uq_cde_default_nid_code", "nid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型")
    applicant_name = Column(String, comment="申请人名称")
    indication = Column(String, comment="适应症")
    registration_class = Column(String, comment="注册分类")
    nid_code = Column(String, comment="NID 编码")


class CDEMarketDrug(BaseModel):
    """上市药品目录表"""

    __tablename__ = "cde_market_drug"
    __table_args__ = (
        Index("idx_cde_market_drug_accept_id", "accept_id"),
        Index("idx_cde_market_drug_createddate", "createddate"),
        Index("idx_cde_market_drug_drgnamecn", "drgnamecn"),
        Index("idx_cde_market_drug_is_downloaded", "is_downloaded"),
        Index("idx_cde_market_drug_public_notice_date", "public_notice_date"),
        Index("idx_cde_market_drug_registerkind", "registerkind"),
        Index("uq_cde_market_drug_acceptid_code", "acceptid_code", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理侧 ID")
    acceptid_code = Column(String, comment="受理侧编码")
    createddate = Column(String, comment="创建日期")
    companys = Column(String, comment="企业名称")
    drgnamecn = Column(String, comment="药品中文名称")
    drug_type = Column(String, comment="药品类型")
    registerkind = Column(String, comment="注册分类")
    attachment = Column(Text, comment="附件")
    is_downloaded = Column(Integer, nullable=False, default=0, comment="是否下载")
    public_notice_date = Column(String, comment="公示日期")


class CDEConsultation(BaseModel):
    """附条件批准公示表"""

    __tablename__ = "cde_consultation"
    __table_args__ = (
        Index("idx_cde_consultation_certificate_validity", "certificate_validity"),
        Index("idx_cde_consultation_conditional_approval_date", "conditional_approval_date"),
        Index("idx_cde_consultation_conditional_study_years", "conditional_study_years"),
        Index("idx_cde_consultation_indication", "indication"),
        Index("idx_cde_consultation_marketing_authorization_holder", "marketing_authorization_holder"),
        Index("idx_cde_consultation_variety_status", "variety_status"),
        Index("uq_cde_consultation_variety_name_indication", "variety_name", "indication", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    variety_name = Column(String, comment="品种名称")
    marketing_authorization_holder = Column(String, comment="上市许可持有人")
    indication = Column(String, comment="适应症")
    conditional_approval_date = Column(String, comment="附条件批准时间")
    conditional_study_years = Column(String, comment="研究时限")
    certificate_validity = Column(String, comment="注册证书有效期")
    variety_status = Column(String, comment="品种状态")


class CDEMaterialApi(BaseModel):
    """原料药登记列表表"""

    __tablename__ = "cde_material_api"
    __table_args__ = (
        Index("idx_cde_material_api_company_name", "company_name"),
        Index("idx_cde_material_api_update_date", "update_date"),
        Index("idx_cde_material_api_validity_period", "validity_period"),
        Index("uq_cde_material_api_registration_number", "registration_number", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, comment="登记号")
    variety_name = Column(String, comment="品种名称")
    company_name = Column(String, comment="企业名称")
    company_address = Column(String, comment="企业地址")
    product_source = Column(String, comment="产品来源")
    package_spec = Column(String, comment="包装规格")
    specification = Column(String, comment="规格")
    update_date = Column(String, comment="更新日期")
    co_review_with_preparation_result = Column(String, comment="与制剂共同审评审批结果")
    validity_period = Column(String, comment="有效期")
    remarks = Column(Text, comment="备注")


class CDEMaterialCertificate(BaseModel):
    """药用辅料登记列表表"""

    __tablename__ = "cde_material_certificate"
    __table_args__ = (
        Index("idx_cde_material_certificate_company_name", "company_name"),
        Index("idx_cde_material_certificate_province", "province"),
        Index("idx_cde_material_certificate_update_date", "update_date"),
        Index("uq_cde_material_certificate_registration_number", "registration_number", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, comment="登记号")
    variety_name = Column(String, comment="品种名称")
    company_name = Column(String, comment="企业名称")
    company_address = Column(String, comment="企业地址")
    product_source = Column(String, comment="产品来源")
    package_spec = Column(String, comment="包装规格")
    specification = Column(String, comment="规格")
    update_date = Column(String, comment="更新日期")
    co_review_with_preparation_result = Column(String, comment="与制剂共同审评审批结果")
    province = Column(String, comment="省份")
    remarks = Column(Text, comment="备注")


class CDEMaterialPackage(BaseModel):
    """药包材登记列表表"""

    __tablename__ = "cde_material_package"
    __table_args__ = (
        Index("idx_cde_material_package_company_name", "company_name"),
        Index("idx_cde_material_package_province", "province"),
        Index("idx_cde_material_package_update_date", "update_date"),
        Index("uq_cde_material_package_registration_number", "registration_number", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number = Column(String, comment="登记号")
    variety_name = Column(String, comment="品种名称")
    company_name = Column(String, comment="企业名称")
    company_address = Column(String, comment="企业地址")
    product_source = Column(String, comment="产品来源")
    package_spec = Column(String, comment="包装规格")
    specification = Column(String, comment="规格")
    update_date = Column(String, comment="更新日期")
    co_review_with_preparation_result = Column(String, comment="与制剂共同审评审批结果")
    province = Column(String, comment="省份")
    remarks = Column(Text, comment="备注")


class CDEChemicalDrug(BaseModel):
    """中国上市化学药品目录表"""

    __tablename__ = "cde_chemical_drug"
    __table_args__ = (
        Index("idx_cde_chemical_drug_approval_number", "approval_number"),
        Index("idx_cde_chemical_drug_drug_name", "drug_name"),
        Index("idx_cde_chemical_drug_id_code", "id_code", unique=True),
        Index("idx_cde_chemical_drug_inclusion_category", "inclusion_category"),
        Index("idx_cde_chemical_drug_marketing_authorization_holder", "marketing_authorization_holder"),
        Index("idx_cde_chemical_drug_marketing_status", "marketing_status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    id_code = Column(String, comment="目录记录编码（业务唯一）")
    approval_number = Column(String, comment="批准文号")
    active_ingredient = Column(String, comment="活性成分（中文）")
    active_ingredient_en = Column(String, comment="活性成分（英文）")
    drug_name = Column(String, comment="药品通用名称（中文）")
    drug_name_en = Column(String, comment="药品通用名称（英文）")
    product_name = Column(String, comment="商品名（中文）")
    product_name_en = Column(String, comment="商品名（英文）")
    dosage_form = Column(String, comment="剂型")
    route_of_administration = Column(String, comment="给药途径")
    strength = Column(String, comment="规格")
    is_reference_listed = Column(String, comment="是否参比制剂目录收载")
    atc_code = Column(String, comment="ATC 代码")
    approval_date = Column(String, comment="批准日期")
    marketing_authorization_holder = Column(String, comment="上市许可持有人")
    manufacturer = Column(String, comment="生产企业")
    marketing_status = Column(String, comment="上市状态")
    inclusion_category = Column(String, comment="收录类别")
    package_insert = Column(String, comment="说明书链接或路径")
    review_report = Column(String, comment="审评报告链接或路径")
    is_downloaded = Column(Integer, nullable=False, default=0, comment="详情 HTML 是否已下载")


class CDETimelineAccept(BaseModel):
    """受理号时间线表

    基于 accept_id / acceptid_code 聚合 CDE 各业务表的事件，
    按时间排序形成单一受理号的完整审评审批时间线。

    数据来源覆盖：
    - cde_accept（受理品种）
    - cde_accept_review（审评进度）
    - cde_review_new（新报品种公示）
    - cde_review_supplement（补充申请公示）
    - cde_review_direct（直接审批公示）
    - cde_priority（优先审评）
    - cde_breakthrough（突破性治疗）
    - cde_default（临床试验默示许可）
    - cde_market_drug（上市药品目录）
    """

    __tablename__ = "cde_timeline_accept"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    accept_id = Column(String, comment="受理号")
    acceptid_code = Column(String, comment="CDE 受理侧编码")
    drug_name = Column(String, comment="药品名称")
    drug_type = Column(String, comment="药品类型（中药/化药/生物制品）")
    company_name = Column(String, comment="企业名称（申请单位/注册申请人）")
    event_type = Column(
        String, comment="事件类型：受理/审评进度/新报公示/补充申请/直接审批/优先审评/突破性治疗/默示许可/上市药品"
    )
    event_date = Column(String, comment="事件日期")
    event_status = Column(String, comment="事件状态/结论（如审评状态、公示类型等）")
    source_table = Column(String, comment="数据来源表名")
    remark = Column(Text, comment="备注/补充信息（如适应症、审评理由等）")
    sort_order = Column(Integer, default=0, comment="排序序号")


class CDETimelineCompany(BaseModel):
    """企业时间线表

    跨 CDE 各业务表，按企业维度汇总所有业务事件的时间线。
    一条源记录若包含多个企业（以 ``;`` 分隔），
    会拆分为多条时间线记录，company_name 存单个企业名，
    raw_company_name 保留原始值便于回溯。
    """

    __tablename__ = "cde_timeline_company"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    company_name = Column(String, comment="企业名称（已拆分，单条记录只含一个企业）")
    raw_company_name = Column(String, comment="原始企业名称（来源表中的原始字段值，可能含多个企业）")
    company_role = Column(String, comment="企业角色：申请企业/注册申请人/申请单位/申请人/上市许可持有人/生产企业/企业")
    event_type = Column(
        String,
        comment="事件类型：受理/审评进度/沟通交流/优先审评/突破性治疗/附条件批准/默示许可/上市药品/原料药登记/药用辅料登记/药包材登记/上市化学药品",
    )
    event_date = Column(String, comment="事件日期")
    drug_name = Column(String, comment="关联品种名称")
    accept_id = Column(String, comment="关联受理号")
    source_table = Column(String, comment="数据来源表名")
    source_id = Column(Integer, comment="来源表主键 ID")

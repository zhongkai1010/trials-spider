"""临床试验变更日志表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class CDETrialChangeLog(BaseModel):
    """临床试验变更日志表"""

    __tablename__ = "cde_trial_change_log"
    __table_args__ = (Index("idx_cde_trial_change_log_unique", "registration_number", "source_date", "compare_date", unique=True),)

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

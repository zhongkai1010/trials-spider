"""临床试验变更日志表 ORM 模型."""

from __future__ import annotations

from datetime import date

from database.types import FlexibleDate

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CDETrialChangeLog(BaseModel):
    """临床试验变更日志表"""

    __tablename__ = "cde_trial_change_log"
    __table_args__ = (
        Index(
            "idx_cde_trial_change_log_unique",
            "registration_number",
            "source_date",
            "compare_date",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    source_date: Mapped[date] = mapped_column(FlexibleDate, nullable=False, comment="源快照日期")
    compare_date: Mapped[date] = mapped_column(FlexibleDate, nullable=False, comment="对比快照日期")
    related_registration_number_old: Mapped[str | None] = mapped_column(String, comment="关联登记号(变更前)")
    related_registration_number_new: Mapped[str | None] = mapped_column(String, comment="关联登记号(变更后)")
    former_name_old: Mapped[str | None] = mapped_column(String, comment="曾用名(变更前)")
    former_name_new: Mapped[str | None] = mapped_column(String, comment="曾用名(变更后)")
    popular_title_old: Mapped[str | None] = mapped_column(String, comment="通俗题目(变更前)")
    popular_title_new: Mapped[str | None] = mapped_column(String, comment="通俗题目(变更后)")
    trial_protocol_dup_reason_old: Mapped[str | None] = mapped_column(String, comment="试验方案重复理由(变更前)")
    trial_protocol_dup_reason_new: Mapped[str | None] = mapped_column(String, comment="试验方案重复理由(变更后)")
    latest_protocol_version_old: Mapped[str | None] = mapped_column(String, comment="最新方案版本号(变更前)")
    latest_protocol_version_new: Mapped[str | None] = mapped_column(String, comment="最新方案版本号(变更后)")
    version_date_old: Mapped[date | None] = mapped_column(FlexibleDate, comment="版本日期(变更前)")
    version_date_new: Mapped[date | None] = mapped_column(FlexibleDate, comment="版本日期(变更后)")
    contact_name_old: Mapped[str | None] = mapped_column(String, comment="联系人姓名(变更前)")
    contact_name_new: Mapped[str | None] = mapped_column(String, comment="联系人姓名(变更后)")
    contact_landline_old: Mapped[str | None] = mapped_column(String, comment="联系人座机(变更前)")
    contact_landline_new: Mapped[str | None] = mapped_column(String, comment="联系人座机(变更后)")
    contact_mobile_old: Mapped[str | None] = mapped_column(String, comment="联系人手机(变更前)")
    contact_mobile_new: Mapped[str | None] = mapped_column(String, comment="联系人手机(变更后)")
    contact_email_old: Mapped[str | None] = mapped_column(String, comment="联系人邮箱(变更前)")
    contact_email_new: Mapped[str | None] = mapped_column(String, comment="联系人邮箱(变更后)")
    contact_address_old: Mapped[str | None] = mapped_column(String, comment="联系人地址(变更前)")
    contact_address_new: Mapped[str | None] = mapped_column(String, comment="联系人地址(变更后)")
    contact_zip_code_old: Mapped[str | None] = mapped_column(String, comment="联系人邮编(变更前)")
    contact_zip_code_new: Mapped[str | None] = mapped_column(String, comment="联系人邮编(变更后)")
    funding_source_old: Mapped[str | None] = mapped_column(String, comment="经费来源(变更前)")
    funding_source_new: Mapped[str | None] = mapped_column(String, comment="经费来源(变更后)")
    inclusion_criteria_old: Mapped[str | None] = mapped_column(Text, comment="入选标准(变更前)")
    inclusion_criteria_new: Mapped[str | None] = mapped_column(Text, comment="入选标准(变更后)")
    exclusion_criteria_old: Mapped[str | None] = mapped_column(Text, comment="排除标准(变更前)")
    exclusion_criteria_new: Mapped[str | None] = mapped_column(Text, comment="排除标准(变更后)")
    insurance_for_subjects_old: Mapped[str | None] = mapped_column(String, comment="受试者保险(变更前)")
    insurance_for_subjects_new: Mapped[str | None] = mapped_column(String, comment="受试者保险(变更后)")
    principal_investigator_info_old: Mapped[str | None] = mapped_column(Text, comment="主要研究者信息(变更前)")
    principal_investigator_info_new: Mapped[str | None] = mapped_column(Text, comment="主要研究者信息(变更后)")
    participating_institutions_info_old: Mapped[str | None] = mapped_column(Text, comment="参加机构信息(变更前)")
    participating_institutions_info_new: Mapped[str | None] = mapped_column(Text, comment="参加机构信息(变更后)")
    trial_status_old: Mapped[str | None] = mapped_column(String, comment="试验状态(变更前)")
    trial_status_new: Mapped[str | None] = mapped_column(String, comment="试验状态(变更后)")
    current_enrollment_domestic_old: Mapped[int | None] = mapped_column(Integer, comment="国内当前入组人数(变更前)")
    current_enrollment_domestic_new: Mapped[int | None] = mapped_column(Integer, comment="国内当前入组人数(变更后)")
    current_enrollment_foreign_old: Mapped[int | None] = mapped_column(Integer, comment="国际当前入组人数(变更前)")
    current_enrollment_foreign_new: Mapped[int | None] = mapped_column(Integer, comment="国际当前入组人数(变更后)")

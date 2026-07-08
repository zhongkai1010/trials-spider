"""CFDI 机构变更记录表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CFDIInstitutionChange(BaseModel):
    """CFDI 机构变更记录表"""

    __tablename__ = "cfdi_institution_change"
    __table_args__ = (
        Index("idx_cfdi_institution_change_registration_number", "registration_number"),
        Index("idx_cfdi_institution_change_source_time", "source_time"),
        Index("idx_cfdi_institution_change_unique", "registration_number", "source_time", "compare_time", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str] = mapped_column(String, nullable=False, comment="登记号")
    original_path_file: Mapped[str | None] = mapped_column(String, comment="原路径文件")
    compare_path_file: Mapped[str | None] = mapped_column(String, comment="比较路径文件")
    source_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="来源时间")
    compare_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="比较时间")
    institution_name_old: Mapped[str | None] = mapped_column(String, comment="机构名称（旧值）")
    institution_name_new: Mapped[str | None] = mapped_column(String, comment="机构名称（新值）")
    institution_level_old: Mapped[str | None] = mapped_column(String, comment="机构级别（旧值）")
    institution_level_new: Mapped[str | None] = mapped_column(String, comment="机构级别（新值）")
    address_old: Mapped[str | None] = mapped_column(String, comment="地址（旧值）")
    address_new: Mapped[str | None] = mapped_column(String, comment="地址（新值）")
    other_address_old: Mapped[str | None] = mapped_column(String, comment="其他地址（旧值）")
    other_address_new: Mapped[str | None] = mapped_column(String, comment="其他地址（新值）")
    contact_person_old: Mapped[str | None] = mapped_column(String, comment="联系人（旧值）")
    contact_person_new: Mapped[str | None] = mapped_column(String, comment="联系人（新值）")
    contact_info_old: Mapped[str | None] = mapped_column(String, comment="联系方式（旧值）")
    contact_info_new: Mapped[str | None] = mapped_column(String, comment="联系方式（新值）")
    first_registration_time_old: Mapped[date | None] = mapped_column(FlexibleDate, comment="首次注册时间（旧值）")
    first_registration_time_new: Mapped[date | None] = mapped_column(FlexibleDate, comment="首次注册时间（新值）")
    registration_time_old: Mapped[date | None] = mapped_column(FlexibleDate, comment="注册时间（旧值）")
    registration_time_new: Mapped[date | None] = mapped_column(FlexibleDate, comment="注册时间（新值）")
    registration_status_old: Mapped[str | None] = mapped_column(String, comment="注册状态（旧值）")
    registration_status_new: Mapped[str | None] = mapped_column(String, comment="注册状态（新值）")
    registered_specialty_and_principal_investigator_old: Mapped[str | None] = mapped_column(Text, comment="注册专业和主要研究者（旧值）")
    registered_specialty_and_principal_investigator_new: Mapped[str | None] = mapped_column(Text, comment="注册专业和主要研究者（新值）")
    supervision_inspection_info_old: Mapped[str | None] = mapped_column(Text, comment="监督检查信息（旧值）")
    supervision_inspection_info_new: Mapped[str | None] = mapped_column(Text, comment="监督检查信息（新值）")

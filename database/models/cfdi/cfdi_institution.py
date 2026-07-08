"""CFDI 机构表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CFDIInstitution(BaseModel):
    """CFDI 机构表"""

    __tablename__ = "cfdi_institution"
    __table_args__ = (
        Index("idx_cfdi_institution_institution_name", "institution_name"),
        Index("idx_cfdi_institution_is_parsed", "is_parsed"),
        Index("idx_cfdi_institution_province", "province"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str | None] = mapped_column(String, unique=True, comment="登记号")
    institution_name: Mapped[str | None] = mapped_column(String, comment="机构名称")
    specialty_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
        comment="专业总数",
    )
    investigator_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
        comment="研究者总数",
    )
    institution_level: Mapped[str | None] = mapped_column(String, comment="机构级别")
    address: Mapped[str | None] = mapped_column(String, comment="地址")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    district: Mapped[str | None] = mapped_column(String, comment="区")
    other_address: Mapped[str | None] = mapped_column(String, comment="其他地址")
    contact_person: Mapped[str | None] = mapped_column(String, comment="联系人")
    contact_info: Mapped[str | None] = mapped_column(String, comment="联系方式")
    first_registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="首次注册时间")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="注册时间")
    cancellation_registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="取消备案时间")
    registration_status: Mapped[str | None] = mapped_column(String, comment="注册状态")
    registered_specialty_and_principal_investigator: Mapped[str | None] = mapped_column(Text, comment="注册专业和主要研究者")
    supervision_inspection_info: Mapped[str | None] = mapped_column(Text, comment="监督检查信息")
    companyId: Mapped[str | None] = mapped_column(String, comment="企业 ID")
    is_download: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否下载")
    is_manual: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否手动录入")
    is_update: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否已更新")
    is_parsed: Mapped[int | None] = mapped_column(Integer, default=0, comment="是否已解析")

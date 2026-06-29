"""药用辅料登记列表表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class CDEMaterialCertificate(BaseModel):
    """药用辅料登记列表表"""

    __tablename__ = "cde_material_certificate"
    __table_args__ = (
        Index("idx_cde_material_certificate_company_name", "company_name"),
        Index("idx_cde_material_certificate_province", "province"),
        Index("idx_cde_material_certificate_update_date", "update_date"),
        Index("uq_cde_material_certificate_registration_number", "registration_number", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    registration_number: Mapped[str | None] = mapped_column(String, comment="登记号")
    variety_name: Mapped[str | None] = mapped_column(String, comment="品种名称")
    company_name: Mapped[str | None] = mapped_column(String, comment="企业名称")
    company_address: Mapped[str | None] = mapped_column(String, comment="企业地址")
    product_source: Mapped[str | None] = mapped_column(String, comment="产品来源")
    package_spec: Mapped[str | None] = mapped_column(String, comment="包装规格")
    specification: Mapped[str | None] = mapped_column(String, comment="规格")
    update_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="更新日期")
    co_review_with_preparation_result: Mapped[str | None] = mapped_column(String, comment="与制剂共同审评审批结果")
    province: Mapped[str | None] = mapped_column(String, comment="省份")
    remarks: Mapped[str | None] = mapped_column(Text, comment="备注")

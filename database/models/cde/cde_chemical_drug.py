"""中国上市化学药品目录表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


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

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    id_code: Mapped[str | None] = mapped_column(String, comment="目录记录编码（业务唯一）")
    approval_number: Mapped[str | None] = mapped_column(String, comment="批准文号")
    active_ingredient: Mapped[str | None] = mapped_column(String, comment="活性成分（中文）")
    active_ingredient_en: Mapped[str | None] = mapped_column(String, comment="活性成分（英文）")
    drug_name: Mapped[str | None] = mapped_column(String, comment="药品通用名称（中文）")
    drug_name_en: Mapped[str | None] = mapped_column(String, comment="药品通用名称（英文）")
    product_name: Mapped[str | None] = mapped_column(String, comment="商品名（中文）")
    product_name_en: Mapped[str | None] = mapped_column(String, comment="商品名（英文）")
    dosage_form: Mapped[str | None] = mapped_column(String, comment="剂型")
    route_of_administration: Mapped[str | None] = mapped_column(String, comment="给药途径")
    strength: Mapped[str | None] = mapped_column(String, comment="规格")
    is_reference_listed: Mapped[str | None] = mapped_column(String, comment="是否参比制剂目录收载")
    atc_code: Mapped[str | None] = mapped_column(String, comment="ATC 代码")
    approval_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="批准日期")
    marketing_authorization_holder: Mapped[str | None] = mapped_column(String, comment="上市许可持有人")
    manufacturer: Mapped[str | None] = mapped_column(String, comment="生产企业")
    marketing_status: Mapped[str | None] = mapped_column(String, comment="上市状态")
    inclusion_category: Mapped[str | None] = mapped_column(String, comment="收录类别")
    package_insert: Mapped[str | None] = mapped_column(String, comment="说明书链接或路径")
    review_report: Mapped[str | None] = mapped_column(String, comment="审评报告链接或路径")
    is_downloaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="详情 HTML 是否已下载")

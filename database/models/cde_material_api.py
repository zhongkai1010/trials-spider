"""原料药登记列表表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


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

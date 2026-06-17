"""国家代码表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class RegionCountryCode(BaseModel):
    """国家代码表"""

    __tablename__ = "region_country_code"
    __table_args__ = (
        Index("idx_region_country_code_iso3", "iso3"),
        Index("idx_region_country_code_numeric_code", "numeric_code"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name_zh = Column(String, comment="中文简称")
    name_en = Column(String, comment="英文简称")
    iso2 = Column(String, unique=True, comment="ISO 双字母代码")
    iso3 = Column(String, comment="ISO 三字母代码")
    numeric_code = Column(String, comment="数字代码")
    phone_code = Column(String, comment="电话区号")
    domain_suffix = Column(String, comment="域名后缀")
    remark = Column(Text, comment="备注")
    icon = Column(String, comment="图标")

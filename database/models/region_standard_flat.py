"""标准化行政区划扁平表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class RegionStandardFlat(BaseModel):
    """标准化行政区划扁平表"""

    __tablename__ = "region_standard_flat"
    __table_args__ = (
        Index(
            "uq_region_standard_flat_location",
            "country_name",
            "province_name",
            "city_name",
            "district_name",
            "street_name",
            unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    target_name = Column(String, comment="目标名称")
    target_level = Column(String, comment="目标级别")
    ad_code = Column(String, comment="行政区划代码")
    country_name = Column(String, comment="国家名称")
    province_name = Column(String, comment="省名称")
    city_name = Column(String, comment="市名称")
    district_name = Column(String, comment="区名称")
    street_name = Column(String, comment="街道名称")
    full_path = Column(String, comment="完整路径")
    search_keywords = Column(String, comment="搜索关键词")
    iso2_code = Column(String, comment="ISO 双字母代码")
    iso3_code = Column(String, comment="ISO 三字母代码")
    postal_code = Column(String, comment="邮编")
    source_type = Column(String, comment="来源类型")
    admin_type = Column(String, comment="管理类型")

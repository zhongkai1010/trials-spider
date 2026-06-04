"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String, Text

from database import BaseModel


class RegionXzqhMca(BaseModel):
    """行政区划表（民政部数据）"""

    __tablename__ = "region_xzqh_mca"
    __table_args__ = (
        Index("idx_region_xzqh_mca_province", "province"),
        Index("idx_region_xzqh_mca_admin_division_code", "admin_division_code"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    province = Column(String, comment="省")
    prefecture = Column(String, comment="地")
    county = Column(String, comment="县")
    seat = Column(String, comment="驻地")
    admin_level = Column(String, comment="级别")
    type = Column(String, comment="类型")
    population = Column(String, comment="人口")
    area = Column(String, comment="面积")
    area_code = Column(String, comment="区号")
    postal_code = Column(String, comment="邮编")
    admin_division_code = Column(String, comment="行政区划代码")


class RegionDmfwMca(BaseModel):
    """行政区划表（代码范围民政部数据）"""

    __tablename__ = "region_dmfw_mca"
    __table_args__ = (
        Index("idx_region_dmfw_mca_province_city_district", "province", "city", "district"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    code = Column(String, unique=True, comment="行政区划代码")
    level = Column(String, comment="级别")
    type = Column(String, comment="类型")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    street = Column(String, comment="街道")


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

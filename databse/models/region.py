"""trials-spider model file"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from databse.base import BaseModel


class RegionXzqhMca(BaseModel):
    """行政区划表（民政部数据）"""

    __tablename__ = "region_xzqh_mca"

    id = Column(Integer, primary_key=True, autoincrement=True)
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
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")


class RegionDmfwMca(BaseModel):
    """行政区划表（代码范围民政部数据）"""

    __tablename__ = "region_dmfw_mca"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String, unique=True, comment="行政区划代码")
    level = Column(String, comment="级别")
    type = Column(String, comment="类型")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    street = Column(String, comment="街道")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")


class RegionCountryCode(BaseModel):
    """国家代码表"""

    __tablename__ = "region_country_code"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name_zh = Column(String, comment="中文简称")
    name_en = Column(String, comment="英文简称")
    iso2 = Column(String, comment="ISO 双字母代码")
    iso3 = Column(String, comment="ISO 三字母代码")
    numeric_code = Column(String, comment="数字代码")
    phone_code = Column(String, comment="电话区号")
    domain_suffix = Column(String, comment="域名后缀")
    remark = Column(Text, comment="备注")
    icon = Column(String, comment="图标")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")


class RegionStandardFlat(BaseModel):
    """标准化行政区划扁平表"""

    __tablename__ = "region_standard_flat"

    id = Column(Integer, primary_key=True, autoincrement=True)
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
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")

    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

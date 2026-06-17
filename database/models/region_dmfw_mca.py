"""行政区划表（代码范围民政部数据） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

from database import BaseModel


class RegionDmfwMca(BaseModel):
    """行政区划表（代码范围民政部数据）"""

    __tablename__ = "region_dmfw_mca"
    __table_args__ = (Index("idx_region_dmfw_mca_province_city_district", "province", "city", "district"),)

    id = Column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    code = Column(String, unique=True, comment="行政区划代码")
    level = Column(String, comment="级别")
    type = Column(String, comment="类型")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    street = Column(String, comment="街道")

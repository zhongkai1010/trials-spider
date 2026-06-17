"""行政区划表（民政部数据） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Column, Index, Integer, String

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

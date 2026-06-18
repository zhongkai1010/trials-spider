"""行政区划表（代码范围民政部数据） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class RegionDmfwMca(BaseModel):
    """行政区划表（代码范围民政部数据）"""

    __tablename__ = "region_dmfw_mca"
    __table_args__ = (
        Index("idx_region_dmfw_mca_province_city_district", "province", "city", "district"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    code: Mapped[str | None] = mapped_column(String, unique=True, comment="行政区划代码")
    level: Mapped[str | None] = mapped_column(String, comment="级别")
    type: Mapped[str | None] = mapped_column(String, comment="类型")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    district: Mapped[str | None] = mapped_column(String, comment="区")
    street: Mapped[str | None] = mapped_column(String, comment="街道")

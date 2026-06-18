"""行政区划表（民政部数据） ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String

from sqlalchemy.orm import Mapped, mapped_column
from database import BaseModel


class RegionXzqhMca(BaseModel):
    """行政区划表（民政部数据）"""

    __tablename__ = "region_xzqh_mca"
    __table_args__ = (
        Index("idx_region_xzqh_mca_province", "province"),
        Index("idx_region_xzqh_mca_admin_division_code", "admin_division_code"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    prefecture: Mapped[str | None] = mapped_column(String, comment="地")
    county: Mapped[str | None] = mapped_column(String, comment="县")
    seat: Mapped[str | None] = mapped_column(String, comment="驻地")
    admin_level: Mapped[str | None] = mapped_column(String, comment="级别")
    type: Mapped[str | None] = mapped_column(String, comment="类型")
    population: Mapped[str | None] = mapped_column(String, comment="人口")
    area: Mapped[str | None] = mapped_column(String, comment="面积")
    area_code: Mapped[str | None] = mapped_column(String, comment="区号")
    postal_code: Mapped[str | None] = mapped_column(String, comment="邮编")
    admin_division_code: Mapped[str | None] = mapped_column(String, comment="行政区划代码")

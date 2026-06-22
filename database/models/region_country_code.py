"""国家代码表 ORM 模型."""

from __future__ import annotations

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class RegionCountryCode(BaseModel):
    """国家代码表"""

    __tablename__ = "region_country_code"
    __table_args__ = (Index("idx_region_country_code_iso3", "iso3"), Index("idx_region_country_code_numeric_code", "numeric_code"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name_zh: Mapped[str | None] = mapped_column(String, comment="中文简称")
    name_en: Mapped[str | None] = mapped_column(String, comment="英文简称")
    iso2: Mapped[str | None] = mapped_column(String, unique=True, comment="ISO 双字母代码")
    iso3: Mapped[str | None] = mapped_column(String, comment="ISO 三字母代码")
    numeric_code: Mapped[str | None] = mapped_column(String, comment="数字代码")
    phone_code: Mapped[str | None] = mapped_column(String, comment="电话区号")
    domain_suffix: Mapped[str | None] = mapped_column(String, comment="域名后缀")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
    icon: Mapped[str | None] = mapped_column(String, comment="图标(链接)")
    icon_base64: Mapped[str | None] = mapped_column(Text, comment="图标(base64)")

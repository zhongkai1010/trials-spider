"""标准企业表 ORM 模型."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel
from database.types import FlexibleDate


class TrialCompany(BaseModel):
    """标准企业表"""

    __tablename__ = "trials_company"
    __table_args__ = (
        Index("idx_trials_company_name", "name"),
        Index("idx_trials_company_clean_name", "clean_name"),
        Index("idx_trials_company_category", "category"),
        Index("idx_trials_company_is_manual", "is_manual"),
        Index("idx_trials_company_match_status", "match_status"),
        Index("idx_trials_company_cn_match_pending", "category", "is_manual", "match_status"),
        Index("idx_trials_company_cn_match_pending_id", "category", "is_manual", "match_status", "id"),
        Index("idx_trials_company_region", "country", "province", "city", "district"),
        Index("uq_trials_company_name_clean_name", "name", "clean_name", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="自增主键")
    name: Mapped[str] = mapped_column(String, nullable=False, comment="企业名称")
    clean_name: Mapped[str | None] = mapped_column(String, comment="清洗后名称")
    category: Mapped[str | None] = mapped_column(String, comment="语言分类（cn_pure/eng_pure/cn_eng_mixed）")
    aliases: Mapped[str | None] = mapped_column(Text, comment="别名列表")
    country: Mapped[str | None] = mapped_column(String, comment="国家")
    province: Mapped[str | None] = mapped_column(String, comment="省")
    city: Mapped[str | None] = mapped_column(String, comment="市")
    district: Mapped[str | None] = mapped_column(String, comment="区")
    address: Mapped[str | None] = mapped_column(String, comment="地址")
    license_number: Mapped[str | None] = mapped_column(String, comment="许可证编号")
    unified_social_credit_code: Mapped[str | None] = mapped_column(String, comment="统一社会信用代码")
    classification_code: Mapped[str | None] = mapped_column(String, comment="分类码")
    legal_representative: Mapped[str | None] = mapped_column(String, comment="法定代表人")
    enterprise_principal: Mapped[str | None] = mapped_column(String, comment="企业负责人")
    quality_principal: Mapped[str | None] = mapped_column(String, comment="质量负责人")
    production_principal: Mapped[str | None] = mapped_column(String, comment="生产负责人")
    quality_authorized_person: Mapped[str | None] = mapped_column(String, comment="质量受权人")
    production_scope: Mapped[str | None] = mapped_column(Text, comment="生产范围")
    issuing_authority: Mapped[str | None] = mapped_column(String, comment="发证机关")
    valid_until: Mapped[str | None] = mapped_column(String, comment="有效期至")
    issue_date: Mapped[date | None] = mapped_column(FlexibleDate, comment="发证日期")
    remarks: Mapped[str | None] = mapped_column(Text, comment="备注")
    license_status: Mapped[str | None] = mapped_column(String, comment="许可证状态")
    match_status: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="NMPA匹配状态（0未匹配/1已匹配）")
    is_manual: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="是否手动录入")
    source: Mapped[str | None] = mapped_column(String, comment="数据来源")
    registration_time: Mapped[date | None] = mapped_column(FlexibleDate, comment="登记时间")

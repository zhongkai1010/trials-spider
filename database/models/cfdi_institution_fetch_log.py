"""CFDI 机构验证记录表 ORM 模型."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from database import BaseModel


class CFDIInstitutionFetchLog(BaseModel):
    """CFDI 机构验证记录表。"""

    __tablename__ = "cfdi_institution_fetch_log"
    __table_args__ = (
        Index("idx_cfdi_institution_fetch_log_captcha_id", "captcha_id"),
        Index("idx_cfdi_institution_fetch_log_company_id", "company_id"),
        Index("idx_cfdi_institution_fetch_log_token", "token"),
        Index("idx_cfdi_institution_fetch_log_company_type", "company_id", "institution_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="主键编号")
    captcha_id: Mapped[str | None] = mapped_column(String(191), nullable=True, comment="验证码编号")
    company_id: Mapped[str | None] = mapped_column(String(191), nullable=True, comment="机构 companyId")
    institution_type: Mapped[str | None] = mapped_column(String(32), nullable=True, comment="机构类型：drug/device")
    token: Mapped[str | None] = mapped_column(String(191), nullable=True, comment="验证码校验令牌")
    captcha_response: Mapped[str | None] = mapped_column(Text, nullable=True, comment="验证码获取接口响应 JSON")
    check_request: Mapped[str | None] = mapped_column(Text, nullable=True, comment="验证码校验请求 JSON")
    check_response: Mapped[str | None] = mapped_column(Text, nullable=True, comment="验证码校验响应 JSON")
    remote_request_url: Mapped[str | None] = mapped_column(Text, nullable=True, comment="官网内容请求地址")
    remote_response: Mapped[str | None] = mapped_column(Text, nullable=True, comment="官网内容 JSON 响应")
    remote_raw_text: Mapped[str | None] = mapped_column(Text, nullable=True, comment="官网内容原始文本")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, comment="错误信息")
    is_request_started: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
        comment="是否已发起官网内容请求",
    )
    is_content_fetched: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
        comment="是否已获取官网内容",
    )
    captcha_fetched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="验证码获取时间")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="验证码校验时间")
    request_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="官网内容请求发起时间")
    content_fetched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="官网内容获取时间")

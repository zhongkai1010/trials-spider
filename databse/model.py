"""ORM 声明式基类.

所有业务 model 均继承 ``BaseModel``，自动获得
``sync_guid`` / ``created_at`` / ``updated_at`` 审计字段。
"""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, String, func
from sqlalchemy.orm import DeclarativeBase


class BaseModel(DeclarativeBase):
    """声明式基类 —— 所有 ORM model 继承此类."""

    sync_guid = Column(
        String(36), nullable=False, unique=True, default=lambda: str(uuid.uuid4()), comment="同步唯一标识（UUID）"
    )
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.current_timestamp(), comment="更新时间")

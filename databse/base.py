"""SQLAlchemy 基础配置（向后兼容重导出模块）.

自 databse 子模块拆分后，此文件仅做聚合重导出，
原有 ``from databse.base import ...`` 均保持不变。

子模块:
- ``databse.model``  — ``BaseModel`` 声明式基类
- ``databse.engine`` — 引擎 / 会话 / ``init_db`` / ``session_scope``
- ``databse.tables`` — ``create_tables``
- ``databse.retry``  — ``retry_on_database_lock``
"""

from __future__ import annotations

from databse.engine import (
    AsyncSessionLocal,
    SessionLocal,
    async_engine,
    configure_sqlite_pragmas,
    dispose_engine,
    dispose_engine_async,
    engine,
    get_session_local,
    init_db,
    session_scope,
)
from databse.model import BaseModel
from databse.retry import retry_on_database_lock
from databse.tables import create_tables

__all__ = [
    "AsyncSessionLocal",
    "BaseModel",
    "SessionLocal",
    "async_engine",
    "configure_sqlite_pragmas",
    "create_tables",
    "dispose_engine",
    "dispose_engine_async",
    "engine",
    "get_session_local",
    "init_db",
    "retry_on_database_lock",
    "session_scope",
]

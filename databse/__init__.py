"""trials-spider 数据库 SQLAlchemy 集成包

提供 SQLAlchemy 引擎、会话工厂、声明式基类以及各业务域的 ORM 模型。

子模块:
- ``databse.model``   — ``BaseModel`` 声明式基类
- ``databse.engine``  — 引擎 / 会话 / ``init_db`` / ``session_scope``
- ``databse.tables``  — ``create_tables``
- ``databse.retry``   — ``retry_on_database_lock``
- ``databse.base``    — 向后兼容重导出（所有以上 + BaseModel）
- ``databse.models``  — ORM 模型
- ``databse.repositories`` — Repository 数据访问层
"""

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

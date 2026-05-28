"""trials-spider 数据库 SQLAlchemy 集成包.

提供 SQLAlchemy 引擎、会话工厂、声明式基类以及各业务域的 ORM 模型。
所有公开符号均可通过 ``from databse import ...`` 访问。

子模块:
- ``databse.model``         — ``BaseModel`` 声明式基类
- ``databse.engine``        — 引擎 / 会话 / ``init_db`` / ``session_scope``
- ``databse.setup``         — 数据库初始化与模型注册（``create_tables`` 等）
- ``databse.types``         — ``DatabaseConfig`` / ``FlexibleDate``
- ``databse.utils``         — 日期解析 / 锁重试 / 配置加载 / URL 构建
- ``databse.models``        — ORM 模型
- ``databse.repositories``  — Repository 数据访问层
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
from databse.setup import create_tables
from databse.utils import retry_on_database_lock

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

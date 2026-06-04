"""trials-spider 数据库 SQLAlchemy 集成包.

提供 SQLAlchemy 引擎、会话工厂、声明式基类以及各业务域的 ORM 模型。
所有公开符号均可通过 ``from database import ...`` 访问。

子模块:
- ``database.model``         — ``BaseModel`` 声明式基类
- ``database.engine``        — 引擎 / 会话 / ``init_db`` / ``session_scope``
- ``database.setup``         — 数据库初始化与模型注册（``create_tables`` 等）
- ``database.types``         — ``DatabaseConfig`` / ``FlexibleDate``
- ``database.utils``         — 日期解析 / 锁重试 / 配置加载 / URL 构建
- ``database.models``        — ORM 模型
- ``database.repositories``  — Repository 数据访问层
"""

from database.engine import (
    SessionLocal,
    dispose_scoped_engines,
    engine,
    get_session_local,
    init_db,
    session_scope,
)
from database.model import BaseModel
from database.setup import create_tables
from database.utils import retry_on_database_lock

__all__ = [
    "BaseModel",
    "SessionLocal",
    "create_tables",
    "dispose_scoped_engines",
    "engine",
    "get_session_local",
    "init_db",
    "retry_on_database_lock",
    "session_scope",
]

"""database/setup — 数据库初始化与模型注册.

提供数据库文件→模型模块映射、表收集及建表逻辑。
"""

from database.setup.registry import (
    DB_BASENAME_TO_MODULES,
    KNOWN_DB_BASENAMES,
    get_tables_for_modules,
    resolve_modules_for_db_path,
    tables_for_db_path,
)
from database.setup.tables import create_tables

__all__ = [
    "DB_BASENAME_TO_MODULES",
    "KNOWN_DB_BASENAMES",
    "create_tables",
    "get_tables_for_modules",
    "resolve_modules_for_db_path",
    "tables_for_db_path",
]

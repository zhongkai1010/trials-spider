"""数据库工具集。

汇集日期解析、锁重试、数据库配置加载、SQLite URL 构建。
"""

from __future__ import annotations

import logging
import sqlite3
import time
from configparser import ConfigParser
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional, Union

from sqlalchemy.exc import OperationalError as SAOperationalError

from common.constants import (
    DATABASE_BUSY_TIMEOUT_MS,
    DATABASE_CREATE_IF_NOT_EXISTS,
    DATABASE_DB_MAX_RETRIES,
    DATABASE_DB_RETRY_DELAY,
    DATABASE_PATH,
    DATABASE_SECTION,
    DATABASE_USE_WAL_MODE,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 日期解析
# ---------------------------------------------------------------------------

DateLike = Union[str, date, datetime, None]


def parse_sqlite_date(value: DateLike) -> Optional[date]:
    """将页面文本或库内字符串转为 ``date``。

    支持 ``2026/05/22``、``2026-05-22``、``2026.05.22``、``20260522`` 等格式。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    for fmt in ("%Y/%m/%d", "%Y-%m-%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    if len(raw) >= 8 and raw[:8].isdigit():
        try:
            return datetime.strptime(raw[:8], "%Y%m%d").date()
        except ValueError:
            pass
    return None


# ---------------------------------------------------------------------------
# 数据库锁重试
# ---------------------------------------------------------------------------


def retry_on_database_lock(
    op: Callable[[], None],
    desc: str = "",
    max_retries: int = 5,
    retry_delay: float = 0.3,
) -> None:
    """在 database is locked / busy 时重试执行无参可调用对象.

    Args:
        op: 无参可调用对象（通常为包含若干 DB 操作的闭包）
        desc: 操作描述，用于日志或异常信息
        max_retries: 最大重试次数
        retry_delay: 重试间隔（秒）

    Raises:
        sqlite3.OperationalError: 重试耗尽后仍失败时抛出
    """
    last_err = None
    for attempt in range(max_retries):
        try:
            op()
            return
        except (sqlite3.OperationalError, SAOperationalError) as e:
            last_err = e
            msg = str(e).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_retries - 1:
                logger.warning("数据库锁定重试 %s: %d/%d", desc, attempt + 1, max_retries)
                time.sleep(retry_delay)
            else:
                raise
    if last_err is not None:
        raise last_err
    raise RuntimeError("retry_on_database_lock: unexpected state")


# ---------------------------------------------------------------------------
# 数据库配置加载
# ---------------------------------------------------------------------------


def load_database_config(config: ConfigParser, logger: Optional[logging.Logger] = None):
    """从配置文件中加载数据库配置。返回 ``DatabaseConfig``（延迟导入以避免循环）。"""
    from databse.types import DatabaseConfig

    database_config = DatabaseConfig()
    database_config.database_path = config.get(DATABASE_SECTION, DATABASE_PATH, fallback="")
    database_config.create_if_not_exists = config.getboolean(
        DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True
    )
    database_config.use_wal_mode = config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=True)
    database_config.busy_timeout_ms = config.getint(DATABASE_SECTION, DATABASE_BUSY_TIMEOUT_MS, fallback=30000)
    database_config.db_max_retries = config.getint(DATABASE_SECTION, DATABASE_DB_MAX_RETRIES, fallback=5)
    database_config.db_retry_delay = config.getfloat(DATABASE_SECTION, DATABASE_DB_RETRY_DELAY, fallback=0.3)
    if logger:
        logger.info("  数据库文件路径: %s", database_config.database_path)
        logger.info("  数据库不存在时是否自动创建: %s", database_config.create_if_not_exists)
        logger.info("  是否启用 WAL 模式: %s", database_config.use_wal_mode)
        logger.info("  数据库锁定等待超时（毫秒）: %s", database_config.busy_timeout_ms)
        logger.info("  遇到 database is locked / busy 时的重试次数: %s", database_config.db_max_retries)
        logger.info("  遇到 database is locked / busy 时的重试间隔（秒）: %s", database_config.db_retry_delay)
    return database_config


# ---------------------------------------------------------------------------
# SQLite URL 构建
# ---------------------------------------------------------------------------


def make_sqlite_url(db_path: str, async_mode: bool = False) -> str:
    """根据数据库文件路径生成 SQLAlchemy URL。

    Args:
        db_path: SQLite 文件路径或 ``:memory:``。
        async_mode: 是否为异步引擎生成 ``aiosqlite`` URL。

    Returns:
        SQLAlchemy 连接 URL 字符串。
    """
    if db_path == ":memory:":
        return "sqlite+aiosqlite://" if async_mode else "sqlite://"

    abs_path = Path(db_path).resolve()
    url = abs_path.as_posix()
    return f"sqlite+aiosqlite:///{url}" if async_mode else f"sqlite:///{url}"

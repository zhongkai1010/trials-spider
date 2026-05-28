"""数据库锁重试工具."""

from __future__ import annotations

import logging
import sqlite3
import time
from typing import Callable

from sqlalchemy.exc import OperationalError as SAOperationalError

logger = logging.getLogger(__name__)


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

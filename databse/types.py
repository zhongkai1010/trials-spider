"""SQLAlchemy 自定义类型与数据库配置 dataclass."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy import Date as SADate
from sqlalchemy.types import TypeDecorator

from databse.utils import parse_sqlite_date


@dataclass
class DatabaseConfig:
    """数据库配置"""

    database_path: str = ""
    create_if_not_exists: bool = True
    use_wal_mode: bool = True
    busy_timeout_ms: int = 30000
    db_max_retries: int = 5
    db_retry_delay: float = 0.3


class FlexibleDate(TypeDecorator):
    """兼容 ``YYYY/MM/DD`` 等文本的 Date 列（读写均规范化）。"""

    impl = SADate
    cache_ok = True

    def process_bind_param(self, value: object, dialect: object) -> Optional[date]:
        if value is None:
            return None
        return parse_sqlite_date(value)  # type: ignore[arg-type]

    def process_result_value(self, value: object, dialect: object) -> Optional[date]:
        if value is None:
            return None
        if isinstance(value, date):
            return value
        return parse_sqlite_date(value)  # type: ignore[arg-type]

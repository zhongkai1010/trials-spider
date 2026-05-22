"""日期解析工具（供 ORM 与 Repository 共用）。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional, Union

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

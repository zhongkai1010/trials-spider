"""syn_mysql 表同步匹配键工具。"""

from __future__ import annotations

from typing import Any

from apps.syn_mysql.utils.mysql import _safe_identifier


def fetch_existing_keys(mysql_conn: Any, target_table: str, match_columns: tuple[str, ...]) -> set[tuple[str, ...]]:
    """加载目标表已有匹配键。

    Args:
        mysql_conn: MySQL 连接。
        target_table: 目标表名。
        match_columns: 匹配字段，支持单字段或多字段。

    Returns:
        已存在匹配键集合，键值统一转为去空白字符串 tuple。
    """
    safe_table = _safe_identifier(target_table, "表名")
    safe_cols = ", ".join(_safe_identifier(col, "列名") for col in match_columns)
    existing_keys: set[tuple[str, ...]] = set()

    with mysql_conn.cursor() as cur:
        cur.execute(f"SELECT {safe_cols} FROM {safe_table}")
        for row in cur.fetchall():  # 目标表已有键预加载到内存，后续分页快速判断
            record = dict(row) if isinstance(row, dict) else dict(zip(match_columns, row, strict=False))
            key = build_key(record, match_columns)
            if key:
                existing_keys.add(key)

    return existing_keys


def build_key(row: dict[str, Any], match_columns: tuple[str, ...]) -> tuple[str, ...] | None:
    """根据匹配字段构造标准化键。

    Args:
        row: 行数据。
        match_columns: 匹配字段。

    Returns:
        字段值均非空时返回 tuple，否则返回 None。
    """
    values = tuple(normalize_key_value(row.get(col)) for col in match_columns)
    if not values or any(not value for value in values):  # 任一匹配字段为空都不能可靠匹配
        return None
    return values


def format_key(row: dict[str, Any], match_columns: tuple[str, ...]) -> str:
    """格式化匹配键用于日志输出。

    Args:
        row: 行数据。
        match_columns: 匹配字段。

    Returns:
        ``col=value`` 形式的日志文本。
    """
    parts = [f"{col}={normalize_key_value(row.get(col))}" for col in match_columns]
    return ", ".join(parts)


def normalize_key_value(value: Any) -> str:
    """标准化匹配字段值。

    Args:
        value: 原始字段值。

    Returns:
        去除首尾空白后的字符串；空值返回空字符串。
    """
    return f"{value or ''}".strip()

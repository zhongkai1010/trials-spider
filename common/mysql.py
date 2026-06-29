"""MySQL 连接与跨库同步用的列名工具。"""

from __future__ import annotations

import re
import sqlite3
from typing import Any, cast

import pymysql
import pymysql.cursors
from pymysql.connections import Connection as PyMySQLConnection

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

# 跨 SQLite / MySQL 同步用的唯一标识列名
UID_COLUMN = "uid"


def _safe_identifier(name: str, kind: str = "标识符") -> str:
    """校验 SQL 标识符合法性，防止注入。

    Args:
        name: 待校验的表名或列名。
        kind: 标识符类型描述，用于错误信息。

    Returns:
        反引号包裹的安全标识符。

    Raises:
        ValueError: 标识符包含非法字符。
    """
    if not name or not _IDENTIFIER_RE.match(name):
        raise ValueError(f"非法{kind}: {name!r}")
    return f"`{name}`"


def connect_mysql(
    host: str,
    port: int,
    user: str,
    password: str,
    database: str,
) -> PyMySQLConnection:
    """使用显式参数建立 MySQL 连接。

    Args:
        host: 主机名或 IP。
        port: 端口。
        user: 用户名。
        password: 密码。
        database: 库名。

    Returns:
        ``autocommit=False``、``utf8mb4``、字典行游标的连接；调用方负责 ``commit``/``rollback``/``close``。
    """
    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


def load_mysql_column_names(conn: PyMySQLConnection, table_name: str) -> list[str]:
    """按定义顺序返回当前库中指定表的列名列表。

    Args:
        conn: 已选中 ``database`` 的 MySQL 连接。
        table_name: 表名（不含库前缀）。

    Returns:
        列名列表，顺序与 ``ORDINAL_POSITION`` 一致。
    """
    sql = "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s ORDER BY ORDINAL_POSITION"
    with conn.cursor() as cur:
        cur.execute(sql, (table_name,))
        rows = cast(list[dict[str, Any]], cur.fetchall())
    return [str(row["COLUMN_NAME"]) for row in rows]


def load_sqlite_table_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    """读取 SQLite 表字段名（主库 ``main``）。

    Args:
        conn: SQLite 连接。
        table_name: 表名。

    Returns:
        列名列表，顺序与 ``PRAGMA table_info`` 一致。
    """
    safe_table = _safe_identifier(table_name, "表名")
    rows = conn.execute(f"PRAGMA table_info({safe_table})").fetchall()
    return [str(row[1]) for row in rows]


def build_common_columns_ordered(target_cols: list[str], source_cols: list[str]) -> list[str]:
    """按目标表列顺序返回源与目标的公共字段名。

    Args:
        target_cols: 目标表列顺序。
        source_cols: 源表列名集合（顺序不限，仅用于成员判断）。

    Returns:
        在 ``target_cols`` 中出现且存在于 ``source_cols`` 的列名，顺序与 ``target_cols`` 一致。
    """
    source_set = set(source_cols)
    return [col for col in target_cols if col in source_set]

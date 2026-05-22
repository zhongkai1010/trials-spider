"""MySQL 连接与跨库同步用的列名工具。

连接参数由 ``apps.scripts.web.constants`` 中的 ``WEB_MYSQL_*`` 提供；
``connect_trials_web_mysql`` 在调用时再读取常量，避免 ``common`` 与 ``apps`` 的循环导入。
"""

from __future__ import annotations

import sqlite3

import pymysql
import pymysql.cursors
from pymysql.connections import Connection as PyMySQLConnection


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


def _web_mysql_params() -> tuple[str, int, str, str, str]:
    """加载 web 库连接参数（``apps.scripts.web.constants``）。"""
    from apps.scripts.web.constants import (
        WEB_MYSQL_DATABASE,
        WEB_MYSQL_HOST,
        WEB_MYSQL_PASSWORD,
        WEB_MYSQL_PORT,
        WEB_MYSQL_USER,
    )

    return (
        WEB_MYSQL_HOST,
        WEB_MYSQL_PORT,
        WEB_MYSQL_USER,
        WEB_MYSQL_PASSWORD,
        WEB_MYSQL_DATABASE,
    )


def connect_trials_web_mysql() -> PyMySQLConnection:
    """使用 ``apps.scripts.web.constants`` 中的 ``WEB_MYSQL_*`` 连接 web 业务库。"""
    host, port, user, password, database = _web_mysql_params()
    return connect_mysql(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
    )


def load_mysql_column_names(conn: PyMySQLConnection, table_name: str) -> list[str]:
    """按定义顺序返回当前库中指定表的列名列表。

    Args:
        conn: 已选中 ``database`` 的 MySQL 连接。
        table_name: 表名（不含库前缀）。

    Returns:
        列名列表，顺序与 ``ORDINAL_POSITION`` 一致。
    """
    sql = (
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
        "ORDER BY ORDINAL_POSITION"
    )
    with conn.cursor() as cur:
        cur.execute(sql, (table_name,))
        rows = cur.fetchall()
    return [str(r["COLUMN_NAME"]) for r in rows]


def load_sqlite_table_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    """读取 SQLite 表字段名（主库 ``main``）。

    Args:
        conn: SQLite 连接。
        table_name: 表名。

    Returns:
        列名列表，顺序与 ``PRAGMA table_info`` 一致。
    """
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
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

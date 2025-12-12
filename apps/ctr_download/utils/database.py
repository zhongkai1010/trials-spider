"""
数据库操作模块（apps 版）

封装 CTR 下载相关的数据库操作函数，供 apps/ctr_download 使用。
数据库连接创建请直接使用 common.sqlite.SQLiteClient 和 DatabaseConfig。
"""

import os
import sys
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

# 将项目根目录加入 sys.path，便于导入 common 包
# 使用防重复插入机制，避免多次插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.sqlite import DatabaseConfig, SQLiteClient  # type: ignore


def _get_current_timestamp() -> str:
    """获取当前时间戳（24小时制格式）

    Returns:
        str: 格式为 'YYYY-MM-DD HH:MM:SS' 的时间字符串（24小时制）
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_ctr_trials_undownloaded_count(db: SQLiteClient) -> int:
    """获取 ctr_trials 表中未下载的试验数据总数（is_download = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM ctr_trials 
    WHERE is_download = 0 AND id IS NOT NULL AND id != ''
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_ctr_trials_undownloaded_data(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取 ctr_trials 表中未下载的试验数据（is_download = 0），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, id) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, id 
        FROM ctr_trials 
        WHERE is_download = 0 AND id IS NOT NULL AND id != ''
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, id 
        FROM ctr_trials 
        WHERE is_download = 0 AND id IS NOT NULL AND id != ''
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_ctr_trials_is_download(
    db: SQLiteClient, registration_number: str, is_download: int = 1
) -> None:
    """更新 ctr_trials 表的 is_download 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号
        is_download: 是否已下载（1=已下载，0=未下载）
    """
    update_sql = "UPDATE ctr_trials SET is_download = ? WHERE registration_number = ?"
    db.execute_and_commit(update_sql, (is_download, registration_number))


def batch_update_ctr_trials_is_download(
    db: SQLiteClient,
    registration_numbers: List[str],
    is_download: int = 1,
) -> int:
    """批量更新 ctr_trials 表的 is_download 字段

    使用事务批量更新多条记录，提升更新性能。

    Args:
        db: SQLite 客户端对象
        registration_numbers: 注册号列表
        is_download: 是否已下载（1=已下载，0=未下载）

    Returns:
        int: 更新的记录数
    """
    if not registration_numbers:
        return 0

    try:
        db.conn.execute("BEGIN TRANSACTION")

        current_timestamp = _get_current_timestamp()
        update_sql = """
        UPDATE ctr_trials 
        SET is_download = ?, updated_at = ?
        WHERE registration_number = ?
        """

        updated_count = 0
        for reg_num in registration_numbers:
            cursor = db.conn.execute(
                update_sql, (is_download, current_timestamp, reg_num)
            )
            updated_count += cursor.rowcount

        db.conn.execute("COMMIT")
        return updated_count

    except (sqlite3.OperationalError, sqlite3.DatabaseError) as e:
        db.conn.execute("ROLLBACK")
        raise e


def initialize_database_and_table(
    logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
) -> str:
    """初始化数据库和表结构

    Args:
        logger: 日志对象
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        str: 数据库路径字符串

    Raises:
        RuntimeError: 如果数据库初始化失败
    """
    database_path_str = str(database_path)

    # 确保数据库文件的父目录存在
    database_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建数据库连接并初始化表结构（如果不存在）
    try:
        # 使用统一的数据库配置和客户端（创建连接、设置 busy_timeout、启用 WAL 模式）
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=create_if_not_exists,
        )
        db = SQLiteClient(database_path_str, config)
        logger.info("数据库连接初始化完成")

        # 注意：这里不创建表，因为表应该已经由 scraper 创建
        # 如果表不存在，会在查询时出错，这是预期的行为
        db.close()
    except (sqlite3.OperationalError, sqlite3.DatabaseError, OSError, ValueError) as e:
        error_msg = f"数据库初始化失败: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e

    return database_path_str

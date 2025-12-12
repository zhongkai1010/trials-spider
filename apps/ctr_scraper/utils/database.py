"""
数据库操作模块（apps 版）

封装 CTR 数据库操作函数，供 apps/ctr_scraper 使用。
"""

# ruff: noqa: E402

import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List

# 将项目根目录加入 sys.path，便于导入 common 包
# 使用防重复插入机制，避免多次插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from common.sqlite import SQLiteClient  # type: ignore

from utils.constants import (
    FIELD_REGISTRATION_NUMBER,
    DEFAULT_EMPTY_STRING,
)

# =============================================================================
# 数据库操作常量
# =============================================================================

# 数据库 busy_timeout 配置（毫秒）
DATABASE_BUSY_TIMEOUT_MS = 30000  # 30秒

# 批量操作重试配置
BATCH_OPERATION_MAX_RETRIES = 3  # 最大重试次数
BATCH_OPERATION_RETRY_DELAY_SEC = 0.1  # 初始延迟（秒）


def _get_current_timestamp() -> str:
    """获取当前时间戳（24小时制格式）

    Returns:
        str: 格式为 'YYYY-MM-DD HH:MM:SS' 的时间字符串（24小时制）
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_database_connection(
    database_path: str,
    use_wal_mode: bool = True,
) -> SQLiteClient:
    """创建并配置数据库连接

    注意：调用方应使用上下文管理器（如 contextlib.closing）确保资源释放。

    Args:
        database_path: 数据库文件路径（字符串）
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        SQLiteClient: 配置好的数据库客户端对象
    """
    # 步骤1: 创建数据库连接
    db = SQLiteClient(database_path)

    # 步骤2: 设置 busy_timeout 以处理并发锁定
    db.conn.execute(f"PRAGMA busy_timeout = {DATABASE_BUSY_TIMEOUT_MS}")

    # 步骤3: 如果配置了 WAL 模式，启用它（提高并发性能）
    if use_wal_mode:
        db.execute_and_commit("PRAGMA journal_mode=WAL")

    return db


def create_ctr_trials_table(db: SQLiteClient) -> None:
    """创建 ctr_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials (
        registration_number TEXT PRIMARY KEY,
        research_title TEXT,
        institution TEXT,
        id TEXT,
        research_type TEXT,
        registration_time DATE,
        is_download INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    db.execute_and_commit(create_table_sql)


def ctr_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 ctr_trials 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM ctr_trials WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_ctr_trials_if_not_exists(db: SQLiteClient, data: dict) -> bool:
    """向 ctr_trials 表插入数据（仅在不存在时插入，存在则跳过）

    Args:
        db: SQLite 客户端对象
        data: 数据字典

    Returns:
        bool: 如果插入了新数据返回 True，如果已存在返回 False
    """
    registration_number = data.get("registration_number") or ""
    research_title = data.get("research_title") or ""
    institution = data.get("institution") or ""
    proj_id = data.get("id") or ""
    research_type = data.get("research_type") or ""
    registration_time = data.get("registration_time") or ""

    # 检查数据是否已存在
    if ctr_trials_exists(db, registration_number):
        return False

    # 插入新数据（is_download 默认为 0）
    # 使用24小时制格式的时间戳
    current_timestamp = _get_current_timestamp()
    insert_sql = """
    INSERT INTO ctr_trials (
        registration_number,
        research_title,
        institution,
        id,
        research_type,
        registration_time,
        is_download,
        created_at,
        updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
    """
    params = (
        registration_number,
        research_title,
        institution,
        proj_id,
        research_type,
        registration_time,
        current_timestamp,
        current_timestamp,
    )
    db.execute_and_commit(insert_sql, params)
    return True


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


def batch_insert_or_update_ctr_trials(
    db: SQLiteClient, data_list: List[dict]
) -> tuple[int, int]:
    """批量插入或更新 ctr_trials 表数据

    使用事务批量处理多条数据，大幅提升写入性能。
    添加重试机制处理数据库锁定问题，使用指数退避策略。

    Args:
        db: SQLite 客户端对象
        data_list: 数据字典列表

    Returns:
        tuple: (插入数量, 更新数量)

    Raises:
        sqlite3.Error: 如果重试后仍然失败
    """
    if not data_list:
        return 0, 0

    max_retries = BATCH_OPERATION_MAX_RETRIES
    retry_delay = BATCH_OPERATION_RETRY_DELAY_SEC

    for attempt in range(max_retries):
        try:
            insert_count = 0
            update_count = 0

            # 使用事务批量处理
            db.conn.execute("BEGIN TRANSACTION")

            try:
                current_timestamp = _get_current_timestamp()

                for data in data_list:
                    registration_number = data.get("registration_number") or ""
                    research_title = data.get("research_title") or ""
                    institution = data.get("institution") or ""
                    proj_id = data.get("id") or ""
                    research_type = data.get("research_type") or ""
                    registration_time = data.get("registration_time") or ""

                    # 检查是否存在
                    if ctr_trials_exists(db, registration_number):
                        # 更新 is_download = 0
                        update_sql = """
                        UPDATE ctr_trials SET 
                            is_download = 0,
                            updated_at = ?
                        WHERE registration_number = ?
                        """
                        db.conn.execute(
                            update_sql, (current_timestamp, registration_number)
                        )
                        update_count += 1
                    else:
                        # 插入新数据
                        insert_sql = """
                        INSERT INTO ctr_trials (
                            registration_number, research_title, institution, id,
                            research_type, registration_time, is_download,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
                        """
                        params = (
                            registration_number,
                            research_title,
                            institution,
                            proj_id,
                            research_type,
                            registration_time,
                            current_timestamp,
                            current_timestamp,
                        )
                        db.conn.execute(insert_sql, params)
                        insert_count += 1

                db.conn.execute("COMMIT")
                return insert_count, update_count

            except sqlite3.Error as e:
                db.conn.execute("ROLLBACK")
                raise e

        except sqlite3.OperationalError as e:
            error_msg = str(e).lower()
            # 如果是数据库锁定错误且还有重试次数
            if (
                "locked" in error_msg or "database is locked" in error_msg
            ) and attempt < max_retries - 1:
                # 指数退避：延迟时间逐渐增加
                time.sleep(retry_delay * (2**attempt))
                continue
            else:
                # 其他错误或重试次数用尽，直接抛出异常
                raise
        except sqlite3.Error:
            # 其他 SQLite 错误，直接抛出
            raise

    # 理论上不会执行到这里，因为所有重试失败会抛出异常
    # 但为了满足类型检查，添加此返回语句
    return 0, 0


def save_page_data(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
    use_batch: bool = True,
) -> tuple[int, int]:
    """保存页面数据到数据库（支持批量操作优化）

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID
        use_batch: 是否使用批量操作（默认 True）

    Returns:
        tuple: (成功数量, 失败数量)
    """
    if not row_data_list:
        return 0, 0

    # 优先使用批量操作
    if use_batch:
        try:
            insert_count, update_count = batch_insert_or_update_ctr_trials(
                thread_db, row_data_list
            )

            success_count = insert_count + update_count

            # 记录批量操作日志
            import logging

            logger = logging.getLogger(__name__)
            if insert_count > 0:
                logger.info(f"线程 {thread_id} 批量插入 {insert_count} 条数据成功")
            if update_count > 0:
                logger.info(f"线程 {thread_id} 批量更新 {update_count} 条数据成功")

            return success_count, 0

        except (sqlite3.OperationalError, sqlite3.DatabaseError) as e:
            # 批量操作失败，回退到逐条处理（兼容性）
            import logging

            logger = logging.getLogger(__name__)
            logger.warning(f"线程 {thread_id} 批量操作失败，回退到逐条处理: {e}")
            return save_page_data_fallback(row_data_list, thread_db, thread_id)

    # 不使用批量操作，直接使用逐条处理
    return save_page_data_fallback(row_data_list, thread_db, thread_id)


def save_page_data_fallback(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """保存页面数据到数据库（逐条处理，作为批量操作的降级方案）

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        tuple: (成功数量, 失败数量)
    """
    import logging

    logger = logging.getLogger(__name__)
    success_count = 0
    error_count = 0

    for row_data in row_data_list:
        registration_number = row_data.get(
            FIELD_REGISTRATION_NUMBER, DEFAULT_EMPTY_STRING
        )

        try:
            inserted = insert_ctr_trials_if_not_exists(thread_db, row_data)
            if inserted:
                success_count += 1
                logger.info(
                    f"线程 {thread_id} 新增数据成功：注册号={registration_number}"
                )
            else:
                # 数据已存在，更新 is_download = 0（表示需要重新下载）
                update_ctr_trials_is_download(
                    thread_db, registration_number, is_download=0
                )
                logger.info(
                    f"线程 {thread_id} 数据已存在，跳过：注册号={registration_number}"
                )
                success_count += 1
        except (
            sqlite3.OperationalError,
            sqlite3.DatabaseError,
            sqlite3.IntegrityError,
        ) as e:
            error_count += 1
            logger.error(
                f"线程 {thread_id} 新增数据失败：注册号={registration_number}, 错误={e}"
            )

    return success_count, error_count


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
        # 使用统一的数据库初始化函数（创建连接、设置 busy_timeout、启用 WAL 模式）
        db = create_database_connection(database_path_str, use_wal_mode)
        logger.info("数据库连接初始化完成")

        # 创建表（如果不存在）
        create_ctr_trials_table(db)
        logger.info("数据库表结构初始化完成")
        db.close()
    except (sqlite3.OperationalError, sqlite3.DatabaseError, OSError) as e:
        error_msg = f"数据库初始化失败: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e

    return database_path_str

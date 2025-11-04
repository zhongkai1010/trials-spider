"""CDE 数据存储程序

提供数据存储功能，将解析后的 JSON 文件保存到 SQLite 数据库。
"""

import logging
import os
import sys
from pathlib import Path
from typing import Dict, List

import orjson

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.file import delete_file, get_file_content, get_file_list, get_full_path
from common.log import setup_logger_from_config
from common.sqlite import SQLiteClient
from common.thread import calculate_thread_tasks, run_thread_pool_tasks

from spiders.cde.store.utils import (
    create_table_if_not_exists,
    insert_or_replace_data,
)

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def process_files_range(
    file_list: List,
    start_index: int,
    end_index: int,
    thread_id: int,
    db_path: str,
    sqlite_config: Dict,
    delete_source_file: bool,
) -> Dict:
    """
    处理指定范围的文件

    Args:
        file_list: 所有文件的列表（文件路径字符串）
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        thread_id: 线程ID
        db_path: SQLite 数据库路径
        sqlite_config: SQLite 配置字典
        delete_source_file: 是否删除原始文件

    Returns:
        dict: 处理结果
    """
    # 在线程中创建独立的 SQLite 连接
    # 设置 busy_timeout 为 30000 毫秒（30秒）以处理并发锁定
    thread_db = SQLiteClient(db_path)
    thread_db.conn.execute("PRAGMA busy_timeout = 30000")

    # 如果配置了 WAL 模式，启用它
    if sqlite_config.get("use_wal_mode", True):
        thread_db.execute_and_commit("PRAGMA journal_mode=WAL")

    success_count = 0
    error_count = 0

    for i in range(start_index, end_index + 1):
        if i >= len(file_list):
            break

        file_path_str = file_list[i]
        try:
            # 读取 JSON 文件内容
            json_content = get_file_content(file_path_str, encoding="utf-8")

            # 解析 JSON 数据（使用 orjson）
            data = orjson.loads(json_content)

            # 验证 registration_number
            registration_number = data.get("registration_number", "")
            if not registration_number:
                error_count += 1
                continue

            # 写入 SQLite 数据库
            insert_or_replace_data(thread_db, data)
            success_count += 1

            # 根据配置删除原始文件
            if delete_source_file:
                try:
                    delete_file(file_path_str)
                except Exception:
                    # 忽略删除错误，继续处理下一个文件
                    pass

        except orjson.JSONDecodeError as e:
            file_name = Path(file_path_str).name if file_path_str else "unknown"
            logger.error(f"线程 {thread_id} 解析文件 {file_name} 的 JSON 数据时出错: {e}")
            error_count += 1
        except Exception as e:
            file_name = Path(file_path_str).name if file_path_str else "unknown"
            logger.error(f"线程 {thread_id} 处理文件 {file_name} 时出错: {e}")
            error_count += 1

    # 关闭线程的数据库连接
    thread_db.close()

    return {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }


def run(config: Dict):
    """运行数据存储任务

    从配置信息中读取存储配置，执行数据存储操作。
    从输出目录读取 JSON 文件，并写入 SQLite 数据库。

    Args:
        config: 配置信息字典，包含以下字段：
            - log: 日志配置字典
            - scraper: 抓取器配置字典（包含浏览器配置）
            - parser: 解析配置字典
            - store: 存储配置字典（包含 SQLite 配置）
                - data_dir: 数据目录（JSON 文件所在目录）
                - database_path: SQLite 数据库文件路径
                - max_workers: 并发线程数
                - create_if_not_exists: 如果数据库不存在是否创建
                - use_wal_mode: 是否启用 WAL 模式
                - delete_source_file: 存储成功后是否删除原始 JSON 文件
            - 其他可能的配置项
    """
    # 根据配置初始化 logger
    cde_dir = Path(__file__).parent.parent
    default_log_dir = cde_dir / "logs"
    setup_logger_from_config(
        config=config,
        logger_name=__name__,
        default_log_filename="store.log",
        default_log_dir=default_log_dir,
    )

    # 从配置中读取存储配置
    store_config = config.get("store", {})
    data_dir = store_config.get("data_dir", "")
    database_path = store_config.get("database_path", "")
    max_workers = store_config.get("max_workers", 1)
    create_if_not_exists = store_config.get("create_if_not_exists", True)
    use_wal_mode = store_config.get("use_wal_mode", True)
    delete_source_file = store_config.get("delete_source_file", False)

    # 验证配置
    if not data_dir:
        logger.error("数据目录不能为空")
        return

    if not database_path:
        logger.error("数据库路径不能为空")
        return

    # 获取数据目录的完整路径
    try:
        data_path = get_full_path(data_dir)
        if not data_path.exists():
            logger.error(f"数据目录不存在: {data_path}")
            return
        if not data_path.is_dir():
            logger.error(f"数据路径不是目录: {data_path}")
            return
    except ValueError as e:
        logger.error(f"数据目录路径错误: {e}")
        return

    # 获取 JSON 文件列表
    try:
        file_list = get_file_list(
            str(data_path),
            pattern="*.json",
            recursive=False,
            only_files=True,
        )
    except (FileNotFoundError, NotADirectoryError) as e:
        logger.error(f"获取文件列表失败: {e}")
        return

    if not file_list:
        logger.info("没有找到 JSON 文件")
        return

    logger.info(f"数据目录: {data_path}")
    logger.info(f"找到 {len(file_list)} 个 JSON 文件")
    logger.info(f"数据库路径: {database_path}")

    # 获取数据库文件的完整路径
    try:
        db_path_obj = get_full_path(database_path)
        db_path_str = str(db_path_obj)

        # 检查数据库是否存在
        db_exists = db_path_obj.exists()

        if not db_exists:
            if create_if_not_exists:
                logger.info(f"数据库文件不存在，正在创建: {db_path_str}")
                # 确保数据库文件的父目录存在
                db_path_obj.parent.mkdir(parents=True, exist_ok=True)
            else:
                logger.error(f"数据库文件不存在: {db_path_str}")
                return
        else:
            logger.info(f"数据库文件已存在: {db_path_str}")
    except ValueError as e:
        logger.error(f"数据库路径错误: {e}")
        return

    # 创建数据库连接并初始化表结构（如果不存在）
    try:
        db = SQLiteClient(db_path_str)
        # 设置 busy_timeout 以处理并发锁定
        db.conn.execute("PRAGMA busy_timeout = 30000")

        # 如果配置了 WAL 模式，启用它
        if use_wal_mode:
            db.execute_and_commit("PRAGMA journal_mode=WAL")

        # 创建表（如果不存在）
        create_table_if_not_exists(db)
        db.close()
        logger.info("数据库初始化完成")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        return

    # 如果没有文件，直接返回
    total_files = len(file_list)
    if total_files == 0:
        logger.info("没有文件需要处理")
        return

    # 确保 max_workers 至少为 1
    if max_workers < 1:
        max_workers = 1

    # 多线程处理
    logger.info(f"执行器类型: 线程池")
    logger.info(f"并发数量: {max_workers}")
    logger.info(f"平均每个任务处理: {total_files // max_workers} 个文件")
    logger.info(f"多余文件分配: {total_files % max_workers} 个")

    # 使用任务分配函数（索引从0开始）
    tasks = calculate_thread_tasks(total_files, max_workers, start_index=0)

    # 构建任务参数（将 Path 转换为字符串以支持多线程）
    file_list_str = [str(f) for f in file_list]
    sqlite_config = {
        "use_wal_mode": use_wal_mode,
    }
    task_args = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            db_path_str,
            sqlite_config,
            delete_source_file,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用线程池（数据存储是 I/O 密集型任务）
    results = run_thread_pool_tasks(
        task_args,
        process_files_range,
        max_workers=max_workers,
        desc="存储 JSON 文件到数据库",
    )

    # 汇总统计信息
    total_success = sum(r.get("success_count", 0) for r in results)
    total_error = sum(r.get("error_count", 0) for r in results)

    # 记录统计信息
    logger.info(f"处理完成: 成功 {total_success} 个，失败 {total_error} 个")

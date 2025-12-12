"""CHICTR 数据解析任务处理模块

提供进程级别的文件处理逻辑，包括文件解析、数据库存储等功能。
"""

# ruff: noqa: E402

import os
import shutil
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from queue import Full, Queue
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import logging

from common.file import get_file_content, delete_file  # type: ignore  # ruff: noqa: E402
from common.sqlite import DatabaseConfig, SQLiteClient  # type: ignore  # ruff: noqa: E402

from utils.html import parse_from_html  # ruff: noqa: E402
from utils.database import (  # ruff: noqa: E402
    insert_or_replace_ctr_trials_details,
    update_ctr_trials_details_is_parsed,
)
from utils.log import (  # ruff: noqa: E402
    format_file_process_error,
    format_file_process_failed,
    format_file_process_skipped,
    format_file_process_success,
    format_file_save_error,
    format_file_process_error_simple,
    format_data_insert_success,
    format_data_update_success,
)


@dataclass(frozen=True)
class FileProcessOptions:
    database_path: str
    delete_source_file: bool
    save_path: Optional[str] = None
    use_wal_mode: bool = True


def process_single_file(
    file: Path,
    options: FileProcessOptions,
    db: Optional[SQLiteClient] = None,
) -> Tuple[bool, bool]:
    """
    处理单个文件（读取、解析、写入数据库、复制文件、删除文件）

    Args:
        file: HTML 文件路径
        database_path: 数据库文件路径（字符串），如果提供了 db 参数则忽略
        delete_source_file: 是否删除原始文件
        save_path: 保存目录（如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式
        db: 可选的数据库连接（如果提供则复用，否则创建新连接）

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    logger = logging.getLogger(__name__)

    def _process_with_db(active_db: SQLiteClient) -> Tuple[bool, bool]:
        # 步骤1: 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding="utf-8")

        # 步骤2: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content)

        # 步骤3: 获取 registration_number（用作主键）
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            return False, True  # 失败，但跳过（没有注册号）

        # 步骤4: 写入数据库（根据 registration_number 是否存在决定插入或更新）
        is_inserted = insert_or_replace_ctr_trials_details(active_db, parsed_data)
        if is_inserted:
            logger.info(format_data_insert_success(registration_number))
        else:
            logger.info(format_data_update_success(registration_number))

        # 步骤8: 如果提供了 save_path，先保存文件到指定目录
        if options.save_path:
            try:
                save_path_obj = Path(options.save_path)
                save_path_obj.mkdir(parents=True, exist_ok=True)
                dest_file = save_path_obj / file.name
                shutil.copy2(file, dest_file)
            except OSError as e:
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                logger.error(format_file_save_error(options.save_path, error_msg))

        # 步骤9: 处理文件删除/保留逻辑（如果配置要求删除）
        if options.delete_source_file:
            try:
                delete_file(str(file))
            except OSError:
                pass

        return True, False  # 成功

    try:
        if db is not None:
            return _process_with_db(db)

        # 使用上下文管理器确保连接关闭
        config = DatabaseConfig(
            use_wal_mode=options.use_wal_mode,
            create_if_not_exists=True,
        )
        with closing(SQLiteClient(options.database_path, config)) as managed_db:
            return _process_with_db(managed_db)
    except sqlite3.Error as e:
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        file_name = file.name if hasattr(file, "name") else str(file)
        logger.error(format_file_process_error_simple(file_name, error_msg))
        return False, False


def process_files_range(
    file_list: List[str],
    start_index: int,
    end_index: int,
    thread_id: int,
    options: FileProcessOptions,
    progress_queue: Optional[Queue[int | None]] = None,
) -> Dict[str, int | str]:
    """
    处理指定范围的文件

    Args:
        file_list: 所有文件的列表
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        thread_id: 线程ID
        database_path: 数据库文件路径（字符串）
        delete_source_file: 是否删除原始文件
        save_path: 保存目录如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式
        progress_queue: 进度队列（可选），用于更新进度条

    Returns:
        dict: 处理结果
    """
    logger = logging.getLogger(__name__)

    # 步骤1: 转换路径字符串为 Path 对象（支持多进程序列化，因为进程间传递需要序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]

    # 步骤2: 初始化成功和失败计数器
    success_count = 0
    error_count = 0

    # 步骤3: 创建数据库连接（用于更新 is_parsed 字段，整个进程生命周期内复用）
    config = DatabaseConfig(
        use_wal_mode=options.use_wal_mode,
        create_if_not_exists=True,
    )
    with closing(SQLiteClient(options.database_path, config)) as db:
        # 步骤4: 循环处理指定索引范围内的每个文件（从 start_index 到 end_index）
        for i in range(start_index, end_index + 1):
            # 步骤5: 检查索引是否超出文件列表长度（防止越界）
            if i >= len(file_list_paths):
                break

            # 步骤6: 获取当前要处理的文件路径
            file = file_list_paths[i]
            file_name = file.name if hasattr(file, "name") else str(file)

            # 从文件名提取 registration_number（文件名格式通常是 {registration_number}.html）
            registration_number = None
            if file_name.endswith(".html"):
                registration_number = file_name[:-5]  # 移除 .html 后缀

            try:
                # 步骤7: 调用辅助函数处理单个文件（读取、解析、写入数据库、复制文件、删除文件）
                success, skipped = process_single_file(
                    file,
                    options,
                    db=db,  # 复用同一连接
                )
                # 步骤8: 根据处理结果更新计数器并记录日志（跳过也算错误，成功则增加成功计数）
                if skipped:
                    error_count += 1
                    logger.warning(format_file_process_skipped(thread_id, file_name))
                elif success:
                    success_count += 1
                    logger.info(format_file_process_success(thread_id, file_name))
                    # 步骤9: 解析成功，更新 is_parsed 字段为 1
                    if registration_number:
                        try:
                            update_ctr_trials_details_is_parsed(
                                db, registration_number, is_parsed=1
                            )
                        except sqlite3.Error as e:
                            logger.warning(
                                f"线程 {thread_id} 更新 is_parsed 字段失败：注册号={registration_number}, 错误={e}"
                            )
                else:
                    error_count += 1
                    logger.error(format_file_process_failed(thread_id, file_name))

                # 更新进度条（如果提供了进度队列）
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Full:
                        logger.debug("线程 %s 进度队列已满，跳过更新", thread_id)
            except (ValueError, OSError, sqlite3.Error) as e:
                # 步骤10: 捕获处理文件的异常，记录错误日志并增加失败计数
                error_count += 1
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                file_name = file.name if hasattr(file, "name") else str(file)
                logger.error(format_file_process_error(thread_id, file_name, error_msg))
                # 更新进度条（即使失败也要更新）
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Full:
                        logger.debug("线程 %s 进度队列已满，跳过更新", thread_id)

    # 步骤12: 构建处理结果字典，包含线程ID、索引范围、处理统计等信息
    result = {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }

    # 步骤13: 返回处理结果字典
    return result

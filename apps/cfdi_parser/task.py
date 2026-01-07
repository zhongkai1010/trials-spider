"""
CFDI 数据解析任务处理模块

提供进程级别的文件处理逻辑，包括文件解析、数据库存储等功能。
"""

import logging
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from queue import Full, Queue
from typing import Dict, List, Optional, Tuple

from common.file import delete_file, get_file_content
from common.sqlite import DatabaseConfig, SQLiteClient

from utils.database import (
    update_cfdi_institution_data,
    update_cfdi_institution_is_analyzed,
)
from utils.html import parse_from_html


@dataclass(frozen=True)
class FileProcessOptions:
    """文件处理选项数据类"""

    database_path: str
    html_dir: str
    save_dir: Optional[str]
    use_wal_mode: bool


def process_single_institution(
    registration_number: str,
    options: FileProcessOptions,
    db: Optional[SQLiteClient] = None,
) -> Tuple[bool, bool]:
    """处理单个机构数据

    读取 HTML 文件、解析内容、更新数据库、复制文件到公共库。

    Args:
        registration_number: 备案号
        options: 文件处理选项
        db: 数据库连接（可选），如果提供则复用，否则创建新连接

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    logger = logging.getLogger(__name__)

    def _process_with_db(active_db: SQLiteClient) -> Tuple[bool, bool]:
        try:
            # 步骤1: 构建 HTML 文件路径
            html_file = Path(options.html_dir) / f"{registration_number}.html"
            if not html_file.exists():
                logger.warning(f"文件不存在: {html_file}")
                return False, True  # 失败，但跳过（文件不存在）

            # 步骤2: 读取 HTML 文件内容
            html_content = get_file_content(str(html_file), encoding="utf-8")

            # 步骤3: 解析 HTML 内容，提取结构化数据
            parsed_data = parse_from_html(html_content, registration_number)

            # 步骤4: 更新数据库（更新解析出的字段）
            if parsed_data:
                update_cfdi_institution_data(
                    active_db, registration_number, parsed_data
                )

            # 步骤5: 如果提供了 save_dir，复制文件到公共库目录
            if options.save_dir:
                try:
                    save_dir_obj = Path(options.save_dir)
                    save_dir_obj.mkdir(parents=True, exist_ok=True)
                    dest_file = save_dir_obj / html_file.name
                    shutil.copy2(html_file, dest_file)
                    logger.debug(f"文件已复制到公共库: {dest_file}")
                except OSError as e:
                    logger.error(f"复制文件到公共库失败: {e}")

            # 步骤6: 更新 is_analyzed = 1
            update_cfdi_institution_is_analyzed(active_db, registration_number, 1)

            # 步骤7: 删除下载的 HTML 文件
            try:
                delete_file(str(html_file))
                logger.debug(f"文件已删除: {html_file}")
            except OSError as e:
                logger.warning(f"删除文件失败: {html_file}, error={e}")

            return True, False  # 成功

        except Exception as e:
            logger.error(
                f"处理机构数据失败: registration_number={registration_number}, error={e}",
                exc_info=True,
            )
            return False, False  # 失败

    try:
        if db is not None:
            return _process_with_db(db)
        else:
            config = DatabaseConfig(
                use_wal_mode=options.use_wal_mode,
                create_if_not_exists=False,
            )
            with closing(SQLiteClient(options.database_path, config)) as active_db:
                return _process_with_db(active_db)
    except sqlite3.Error as e:
        logger.error(
            f"数据库操作失败: registration_number={registration_number}, error={e}"
        )
        return False, False


def process_institutions_range(
    registration_numbers: List[str],
    start_index: int,
    end_index: int,
    thread_id: int,
    options: FileProcessOptions,
    progress_queue: Optional[Queue[int | None]] = None,
) -> Dict[str, int | str]:
    """处理指定范围的机构数据

    Args:
        registration_numbers: 所有备案号的列表
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        thread_id: 进程ID
        options: 文件处理选项
        progress_queue: 进度队列（可选），用于更新进度条

    Returns:
        dict: 处理结果
    """
    logger = logging.getLogger(__name__)

    # 步骤1: 初始化成功和失败计数器
    success_count = 0
    error_count = 0

    # 步骤2: 创建数据库连接（整个进程生命周期内复用）
    config = DatabaseConfig(
        use_wal_mode=options.use_wal_mode,
        create_if_not_exists=False,
    )
    with closing(SQLiteClient(options.database_path, config)) as db:
        # 步骤3: 循环处理指定索引范围内的每个备案号
        for i in range(start_index, end_index + 1):
            # 步骤4: 检查索引是否超出列表长度
            if i >= len(registration_numbers):
                break

            # 步骤5: 获取当前要处理的备案号
            registration_number = registration_numbers[i]

            try:
                # 步骤6: 调用辅助函数处理单个机构数据
                success, skipped = process_single_institution(
                    registration_number,
                    options,
                    db=db,  # 复用同一连接
                )

                # 步骤7: 根据处理结果更新计数器并记录日志
                if skipped:
                    error_count += 1
                    logger.warning(
                        f"进程 {thread_id} 跳过处理: registration_number={registration_number}"
                    )
                elif success:
                    success_count += 1
                    logger.info(
                        f"进程 {thread_id} 处理成功: registration_number={registration_number}"
                    )
                else:
                    error_count += 1
                    logger.error(
                        f"进程 {thread_id} 处理失败: registration_number={registration_number}"
                    )

                # 更新进度条（如果提供了进度队列）
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Full:
                        logger.debug(f"进程 {thread_id} 进度队列已满，跳过更新")

            except (ValueError, OSError, sqlite3.Error) as e:
                error_count += 1
                logger.error(
                    f"进程 {thread_id} 处理异常: registration_number={registration_number}, error={e}",
                    exc_info=True,
                )
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Full:
                        pass

    # 步骤8: 返回处理结果
    return {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "success_count": success_count,
        "error_count": error_count,
        "total_processed": success_count + error_count,
    }

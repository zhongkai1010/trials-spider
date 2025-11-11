"""CHICTR 数据解析辅助函数模块

提供文件处理、数据库存储等辅助功能。
"""

import os
import shutil
import sys
from pathlib import Path
from typing import Optional, Tuple

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

import logging

from common.file import delete_file, get_file_content
from common.sqlite import SQLiteClient

from spiders.ctr.parser.core.parser import parse_from_html
from store import (
    insert_or_replace_ctr_trials_details,
    initialize_database,
)

logger = logging.getLogger(__name__)


# =============================================================================
# 日志格式化函数
# =============================================================================


def format_file_process_success(thread_id: int, file_name: str) -> str:
    """格式化文件处理成功日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 成功"


def format_file_process_failed(thread_id: int, file_name: str) -> str:
    """格式化文件处理失败日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 失败"


def format_file_process_skipped(thread_id: int, file_name: str) -> str:
    """格式化文件处理跳过日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 失败: 跳过（没有注册号）"


def format_file_process_error(thread_id: int, file_name: str, error_msg: str) -> str:
    """格式化文件处理错误日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}"


def format_file_save_error(save_path: str, error_msg: str) -> str:
    """格式化文件保存错误日志"""
    return f"保存文件到 {save_path} 时出错: {error_msg}"


def format_file_process_error_simple(file_name: str, error_msg: str) -> str:
    """格式化文件处理错误日志（简单版本）"""
    return f"处理文件 {file_name} 时出错: {error_msg}"


def format_max_workers_auto_set(cpu_count_val: int, max_workers: int) -> str:
    """格式化并发数自动设置日志"""
    return f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"


def format_avg_files_per_task(total_files: int, max_workers: int) -> str:
    """格式化平均每个任务处理文件数日志"""
    return f"平均每个任务处理: {total_files // max_workers} 个文件"


def format_extra_files(total_files: int, max_workers: int) -> str:
    """格式化多余文件分配日志"""
    return f"多余文件分配: {total_files % max_workers} 个"


def format_task_complete(total_success: int, total_error: int) -> str:
    """格式化任务完成日志"""
    return f"处理完成: 成功 {total_success} 个，失败 {total_error} 个"


def format_data_insert_success(registration_number: str) -> str:
    """格式化数据插入成功日志"""
    return f"新增数据成功：注册号={registration_number}"


def format_data_update_success(registration_number: str) -> str:
    """格式化数据更新成功日志"""
    return f"更新数据成功：注册号={registration_number}"


def format_data_write_error(registration_number: str, error_msg: str) -> str:
    """格式化数据写入错误日志"""
    return f"写入数据失败：注册号={registration_number}，错误={error_msg}"


def process_single_file(
    file: Path,
    database_path: str,
    delete_source_file: bool,
    save_path: Optional[str] = None,
    use_wal_mode: bool = True,
    db: Optional[SQLiteClient] = None,  # 新增：可选的数据库连接（优化点 #3）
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
    should_close_db = False
    try:
        # 步骤1: 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding="utf-8")

        # 步骤2: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content)

        # 步骤3: 获取 registration_number（用作主键）
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            return False, True  # 失败，但跳过（没有注册号）

        # 步骤4: 使用传入的连接或创建新连接（优化点 #3：连接复用）
        if db is None:
            db = initialize_database(database_path, use_wal_mode)
            should_close_db = True

        try:
            # 步骤5: 写入数据库（根据 registration_number 是否存在决定插入或更新）
            # 注意：insert_or_replace_ctr_trials_details 会自动设置 is_parsed = 1
            is_inserted = insert_or_replace_ctr_trials_details(db, parsed_data)
            if is_inserted:
                logger.info(format_data_insert_success(registration_number))
            else:
                logger.info(format_data_update_success(registration_number))
        except Exception as e:
            # 捕获数据库写入异常，记录错误日志并重新抛出
            error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
            logger.error(format_data_write_error(registration_number, error_msg))
            raise
        finally:
            # 只有自己创建的连接才关闭（优化点 #3：连接复用）
            if should_close_db and db:
                db.close()

        # 步骤8: 如果提供了 save_path，先保存文件到指定目录
        if save_path:
            try:
                save_path_obj = Path(save_path)
                # 确保保存目录存在
                save_path_obj.mkdir(parents=True, exist_ok=True)
                # 复制文件到保存目录
                dest_file = save_path_obj / file.name
                shutil.copy2(file, dest_file)
            except Exception as e:
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                logger.error(format_file_save_error(save_path, error_msg))
                # 保存失败不影响后续删除操作

        # 步骤9: 处理文件删除/保留逻辑（如果配置要求删除）
        if delete_source_file:
            try:
                delete_file(str(file))
            except Exception:
                # 忽略删除错误，继续执行
                pass

        return True, False  # 成功

    except Exception as e:
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        file_name = file.name if hasattr(file, "name") else str(file)
        logger.error(format_file_process_error_simple(file_name, error_msg))
        return False, False  # 失败


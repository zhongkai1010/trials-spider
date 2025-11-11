"""CHICTR 数据解析任务处理模块

提供进程级别的文件处理逻辑，包括文件解析、数据库存储等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from spiders.ctr.parser.core.utils import (
    format_file_process_error,
    format_file_process_failed,
    format_file_process_skipped,
    format_file_process_success,
    process_single_file,
)
from store import (
    initialize_database,
    update_ctr_trials_details_is_parsed,
)

logger = logging.getLogger(__name__)


def process_files_range(
    file_list: List,
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    delete_source_file: bool,
    save_path: Optional[str] = None,
    use_wal_mode: bool = True,
) -> Dict:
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

    Returns:
        dict: 处理结果
    """
    # 步骤1: 转换路径字符串为 Path 对象（支持多进程序列化，因为进程间传递需要序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]

    # 步骤2: 初始化成功和失败计数器
    success_count = 0
    error_count = 0

    # 步骤3: 创建数据库连接（用于更新 is_parsed 字段，整个进程生命周期内复用）
    db = initialize_database(database_path, use_wal_mode)

    try:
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
                # 优化点 #3：复用数据库连接，避免每个文件都创建新连接
                success, skipped = process_single_file(
                    file,
                    database_path,
                    delete_source_file,
                    save_path,
                    use_wal_mode,
                    db=db,  # 传入复用的连接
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
                        except Exception as e:
                            # 更新字段失败不影响主流程，只记录警告
                            logger.warning(
                                f"线程 {thread_id} 更新 is_parsed 字段失败：注册号={registration_number}, 错误={e}"
                            )
                else:
                    error_count += 1
                    logger.error(format_file_process_failed(thread_id, file_name))
            except Exception as e:
                # 步骤10: 捕获处理文件的异常，记录错误日志并增加失败计数
                error_count += 1
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                file_name = file.name if hasattr(file, "name") else str(file)
                logger.error(format_file_process_error(thread_id, file_name, error_msg))
    finally:
        # 步骤11: 关闭数据库连接（确保资源释放）
        # 优化点 #3：确保连接正确关闭，避免资源泄漏，连接在整个进程生命周期内复用
        try:
            if db:
                db.close()
        except Exception as e:
            logger.warning(f"线程 {thread_id} 关闭数据库连接时出错: {e}")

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

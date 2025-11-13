"""CDE 数据解析任务处理模块

提供进程级别的文件处理逻辑，包括文件解析、数据库存储等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging
from spiders.cde.parser.core.utils import process_single_file
from spiders.cde.parser.core.log import (
    log_thread_skip_file,
    log_thread_success,
    log_thread_failure,
    log_thread_error,
)

logger = logging.getLogger(__name__)


def process_files_range(
    file_list: List,
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    use_wal_mode: bool = True,
    collect_failures: bool = False,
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
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式
        collect_failures: 是否收集失败/跳过记录，供上层聚合

    Returns:
        dict: 处理结果
    """
    # 步骤1: 转换路径字符串为 Path 对象（支持多进程序列化，因为进程间传递需要序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    # Rerun 模式下，上游已对 file_list 进行过滤，此处直接按分配的索引范围处理

    # 步骤2: 初始化成功和失败计数器
    success_count = 0
    error_count = 0

    # 步骤3: 循环处理指定索引范围内的每个文件（从 start_index 到 end_index）
    for i in range(start_index, end_index + 1):
        # 步骤4: 检查索引是否超出文件列表长度（防止越界）
        if i >= len(file_list_paths):
            break

        # 步骤5: 获取当前要处理的文件路径
        file = file_list_paths[i]
        file_name = file.name if hasattr(file, "name") else str(file)

        try:
            # 步骤6: 调用辅助函数处理单个文件（读取、解析、写入数据库、删除文件）
            success, skipped, message, _ = process_single_file(
                file,
                database_path,
                delete_source_file,
                save_dir,
                use_wal_mode,
            )

            # 步骤7: 根据处理结果更新计数器并记录日志（跳过也算错误，成功则增加成功计数）
            if skipped:
                reason = message or "跳过"
                log_thread_skip_file(thread_id, file_name, reason)
                error_count += 1
            elif success:
                log_thread_success(thread_id, file_name)
                success_count += 1
            else:
                reason = message or "未知原因"
                log_thread_failure(thread_id, file_name, reason)
                error_count += 1
        except Exception as e:
            # 步骤8: 捕获处理文件的异常，记录错误日志并增加失败计数
            error_count += 1
            error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
            log_thread_error(thread_id, file_name, error_msg)

    # 步骤9: 构建处理结果字典，包含线程ID、索引范围、处理统计等信息
    result = {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }

    # 步骤10: 返回处理结果字典
    return result

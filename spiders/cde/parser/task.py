"""CDE 数据解析任务处理模块

提供进程级别的文件处理逻辑，包括文件解析、JSON保存等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from spiders.cde.parser.utils import process_single_file

logger = logging.getLogger(__name__)


def process_files_range(
    file_list: List,
    start_index: int,
    end_index: int,
    thread_id: int,
    output_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
) -> Dict:
    """
    处理指定范围的文件

    Args:
        file_list: 所有文件的列表
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        thread_id: 线程ID
        output_path: 输出目录路径
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）

    Returns:
        dict: 处理结果
    """
    # 转换路径字符串为 Path 对象（支持多进程序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    output_path_obj = Path(output_path) if isinstance(output_path, str) else output_path

    success_count = 0
    error_count = 0

    for i in range(start_index, end_index + 1):
        if i >= len(file_list_paths):
            break

        file = file_list_paths[i]
        try:
            success, skipped = process_single_file(
                file,
                output_path_obj,
                delete_source_file,
                save_dir,
            )
            if skipped:
                error_count += 1
            elif success:
                success_count += 1
            else:
                error_count += 1
        except Exception as e:
            error_count += 1
            error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
            file_name = file.name if hasattr(file, "name") else str(file)
            logger.error(f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}")

    result = {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }

    return result

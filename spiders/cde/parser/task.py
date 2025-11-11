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

from common.log import setup_logger_from_config
from spiders.cde.parser.core.utils import process_single_file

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
    log_config: Optional[Dict] = None,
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
        log_config: 日志配置字典（用于在子进程中重新配置 logger）

    Returns:
        dict: 处理结果
    """
    # 步骤0: 在子进程中重新配置 logger（多进程环境需要重新配置）
    global logger
    if log_config is not None:
        config_dict = {"log": log_config}
        # 如果 log_dir 是字符串，需要转换为 Path 对象
        if "log_dir" in log_config and isinstance(log_config["log_dir"], str):
            log_config_copy = log_config.copy()
            log_config_copy["log_dir"] = Path(log_config["log_dir"])
            config_dict = {"log": log_config_copy}
        setup_logger_from_config(
            config=config_dict,
            logger_name=__name__,
            default_log_filename="parser.log",
            default_log_dir=None,
        )
        # 重新获取 logger（因为配置已更新）
        logger = logging.getLogger(__name__)

    # 步骤1: 转换路径字符串为 Path 对象（支持多进程序列化，因为进程间传递需要序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    # TODO[2](健壮性): 过滤不存在/不可读文件并记录；支持跳过大于上限的异常大文件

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
            success, skipped = process_single_file(
                file,
                database_path,
                delete_source_file,
                save_dir,
                use_wal_mode,
            )
            # 步骤7: 根据处理结果更新计数器并记录日志（跳过也算错误，成功则增加成功计数）
            if skipped:
                logger.warning(f"线程 {thread_id} 跳过文件 {file_name}")
                error_count += 1
            elif success:
                logger.info(f"线程 {thread_id} 成功处理文件 {file_name}")
                success_count += 1
            else:
                logger.error(f"线程 {thread_id} 处理文件 {file_name} 失败")
                error_count += 1
        except Exception as e:
            # 步骤8: 捕获处理文件的异常，记录错误日志并增加失败计数
            error_count += 1
            error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
            file_name = file.name if hasattr(file, "name") else str(file)
            logger.error(f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}")
            # TODO[3](诊断): 采集失败样本（受限），含异常类型/堆栈摘要/文件大小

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
    # TODO[4](统计): 汇总每类错误计数与占比（格式化为日志与返回字段）

    # 步骤10: 返回处理结果字典
    return result

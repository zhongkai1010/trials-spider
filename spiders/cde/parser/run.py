"""运行数据解析任务模块"""

import logging
import os
import sys
from multiprocessing import cpu_count
from pathlib import Path
from typing import Dict, List, Optional

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.file import get_file_list
from common.thread import calculate_thread_tasks, run_process_pool_tasks

from spiders.cde.parser.task import process_files_range

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def get_html_files(parser_path: Path) -> Optional[List[Path]]:
    """
    获取 HTML 文件列表

    Args:
        parser_path: 解析目录路径

    Returns:
        Optional[List[Path]]: HTML 文件列表，如果出错返回 None
    """
    try:
        file_list = get_file_list(
            str(parser_path),
            pattern="*.html",
            recursive=False,
            only_files=True,
        )
        return file_list
    except (FileNotFoundError, NotADirectoryError) as e:
        logger.error(f"错误: {e}")
        return None


def run(config: Dict):
    """运行数据解析任务

    从配置信息中读取解析配置，执行数据解析操作。

    Args:
        config: 配置信息字典，包含以下字段：
            - log: 日志配置字典
            - scraper: 抓取器配置字典（包含浏览器配置）
            - parser: 解析配置字典
                - enabled: 是否启用解析任务
                - parser_dir: 解析文件读取目录
                - save_dir: 解析结果保存目录
                - output_dir: 输出目录（JSON 文件保存目录）
                - max_workers: 并发数（可选，默认根据 CPU 数计算）
            - store: 存储配置字典（包含 SQLite 配置）
            - 其他可能的配置项
    """
    # 从配置中读取解析配置
    parser_config = config.get("parser", {})

    # 检查是否启用
    if not parser_config.get("enabled", True):
        logger.info("解析任务已禁用，跳过执行")
        return
    parser_dir = parser_config.get("parser_dir")
    output_dir = parser_config.get("output_dir")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")  # 可能是 None 或 Path 对象

    # 验证必需路径
    if not parser_dir or not output_dir:
        logger.error("解析目录或输出目录不能为空")
        return

    # 确保输出目录存在
    output_dir.mkdir(parents=True, exist_ok=True)

    parser_path = parser_dir
    output_path = output_dir

    # 获取 HTML 文件列表
    file_list = get_html_files(parser_path)
    if file_list is None:
        return

    # 记录文件信息
    logger.info(f"解析目录: {parser_path}")
    logger.info(f"找到 {len(file_list)} 个 HTML 文件")
    logger.info(f"输出目录: {output_path}")

    total_files = len(file_list)
    if total_files == 0:
        logger.info("没有文件需要处理")
        return

    # 合理默认并发度：根据 CPU 数和任务类型计算
    max_workers = parser_config.get("max_workers")
    if max_workers is None:
        cpu_count_val = cpu_count()
        # HTML 解析是 CPU 密集型，默认使用 CPU 核心数
        max_workers = cpu_count_val
        logger.info(
            f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"
        )
    else:
        max_workers = int(max_workers)

    # 确保 max_workers 至少为 1
    if max_workers < 1:
        max_workers = 1

    # 多进程处理（HTML 解析是 CPU 密集型任务，使用进程池）
    logger.info(f"并发数量: {max_workers}")
    logger.info(f"平均每个任务处理: {total_files // max_workers} 个文件")
    logger.info(f"多余文件分配: {total_files % max_workers} 个")

    # 使用任务分配函数（索引从0开始）
    tasks = calculate_thread_tasks(total_files, max_workers, start_index=0)

    # 构建任务参数（将 Path 转换为字符串以支持多进程序列化）
    file_list_str = [str(f) for f in file_list]
    output_path_str = str(output_path)
    save_dir_str = str(save_dir) if save_dir else None
    task_args = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            output_path_str,
            delete_source_file,
            save_dir_str,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用进程池（HTML 解析是 CPU 密集型任务）
    results = run_process_pool_tasks(
        task_args,
        process_files_range,
        max_workers=max_workers,
        desc="解析 HTML 文件",
    )

    # 汇总统计信息
    total_success = sum(r.get("success_count", 0) for r in results)
    total_error = sum(r.get("error_count", 0) for r in results)

    # 记录统计信息
    logger.info(f"处理完成: 成功 {total_success} 个，失败 {total_error} 个")

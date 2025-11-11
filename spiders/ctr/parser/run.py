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
from common.log import setup_logger_from_config
from common.thread import split_tasks, run_with_process_pool

from spiders.ctr.parser.task import process_files_range
from spiders.ctr.parser.core.utils import (
    format_avg_files_per_task,
    format_extra_files,
    format_max_workers_auto_set,
    format_task_complete,
)
from store import (
    create_ctr_trials_details_table,
    initialize_database,
)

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
            - download: 下载器配置字典
            - parser: 解析配置字典
                - enabled: 是否启用解析任务
                - parser_dir: 解析文件读取目录
                - database_path: SQLite 数据库文件路径
                - create_if_not_exists: 如果数据库不存在是否创建
                - use_wal_mode: 是否启用 WAL 模式
                - delete_source_file: 是否删除原始文件
                - max_workers: 并发数（可选，默认根据 CPU 数计算）
            - 其他可能的配置项
    """
    # 初始化解析模块日志
    log_config = config.get("log", {})
    log_dir = log_config.get("log_dir")
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.parser.run",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.parser.task",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.parser.core.utils",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )

    # 步骤1: 从配置中读取解析配置字典
    parser_config = config.get("parser", {})

    # 步骤2: 检查是否启用解析任务（如果未启用则直接返回）
    if not parser_config.get("enabled", True):
        logger.info("解析任务已禁用，跳过执行")
        return

    # 步骤3: 从配置中读取解析目录、数据库路径、删除源文件标志、保存路径
    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_path = parser_config.get("save_path")  # 可能是 None 或 Path 对象
    create_if_not_exists = parser_config.get("create_if_not_exists", True)
    use_wal_mode = parser_config.get("use_wal_mode", True)

    # 步骤4: 验证必需路径（解析目录和数据库路径不能为空）
    if not parser_dir or not database_path:
        logger.error("解析目录或数据库路径不能为空")
        return

    # 步骤5: 设置解析路径和数据库路径变量
    parser_path = parser_dir
    database_path_obj = database_path
    database_path_str = str(database_path_obj)

    # 步骤6: 初始化数据库（检查文件、创建连接、创建表结构）
    # 检查数据库是否存在，如果不存在则创建（如果配置允许）
    db_exists = database_path_obj.exists()
    if not db_exists:
        if create_if_not_exists:
            logger.info(f"数据库文件不存在，正在创建: {database_path_str}")
            # 确保数据库文件的父目录存在
            database_path_obj.parent.mkdir(parents=True, exist_ok=True)
        else:
            logger.error(f"数据库文件不存在: {database_path_str}")
            return
    else:
        logger.info(f"数据库文件已存在: {database_path_str}")

    # 创建数据库连接并初始化表结构
    db = initialize_database(database_path_str, use_wal_mode)
    try:
        create_ctr_trials_details_table(db)
        logger.info("数据库表初始化完成")
    finally:
        db.close()

    # 步骤7: 获取 HTML 文件列表（从解析目录中查找所有 .html 文件）
    file_list = get_html_files(parser_path)
    if file_list is None:
        return

    # 步骤8: 记录文件信息（解析目录、文件数量、数据库路径）
    logger.info(f"解析目录: {parser_path}")
    logger.info(f"找到 {len(file_list)} 个 HTML 文件")
    logger.info(f"数据库路径: {database_path_str}")

    # 步骤9: 获取文件总数，如果为 0 则直接返回
    total_files = len(file_list)
    if total_files == 0:
        logger.info("没有文件需要处理")
        return

    # 步骤10: 计算并发数（如果未指定，则根据 CPU 核心数自动设置，HTML 解析是 CPU 密集型任务）
    max_workers = parser_config.get("max_workers")
    if max_workers is None:
        cpu_count_val = cpu_count()
        # HTML 解析是 CPU 密集型，默认使用 CPU 核心数
        max_workers = cpu_count_val
        logger.info(format_max_workers_auto_set(cpu_count_val, max_workers))
    else:
        max_workers = int(max_workers)

    # 步骤11: 确保 max_workers 至少为 1（防止无效值）
    if max_workers < 1:
        max_workers = 1

    # 步骤12: 记录并发处理信息（并发数量、平均分配、多余文件数量）
    logger.info(f"并发数量: {max_workers}")
    logger.info(format_avg_files_per_task(total_files, max_workers))
    logger.info(format_extra_files(total_files, max_workers))

    # 步骤13: 使用任务分配函数将文件列表分配给各个进程（索引从0开始）
    tasks = split_tasks(total_files, max_workers, start_index=0)

    # 步骤14: 构建任务参数列表（将 Path 对象转换为字符串以支持多进程序列化）
    file_list_str = [str(f) for f in file_list]
    save_path_str = str(save_path) if save_path else None
    task_args = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            database_path_str,
            delete_source_file,
            save_path_str,
            use_wal_mode,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 步骤15: 使用进程池执行任务（HTML 解析是 CPU 密集型任务，使用进程池而非线程池）
    try:
        results = run_with_process_pool(
            task_args,
            process_files_range,
            max_workers=max_workers,
            desc="解析 HTML 文件并写入数据库",
            show_progress=True,
        )
    except SystemExit:
        logger.warning("解析任务被中断")
        raise  # 重新抛出，让上层处理
    except KeyboardInterrupt:
        logger.warning("解析任务被用户中断")
        raise SystemExit("用户中断解析任务")

    # 步骤16: 汇总所有进程的处理结果（统计成功和失败数量）
    total_success = sum(r.get("success_count", 0) for r in results)
    total_error = sum(r.get("error_count", 0) for r in results)

    # 步骤17: 记录最终处理统计信息（成功和失败数量）
    logger.info(format_task_complete(total_success, total_error))

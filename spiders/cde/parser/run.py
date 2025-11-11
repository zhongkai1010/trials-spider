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
from common.thread import split_tasks, run_with_process_pool

from spiders.cde.parser.task import process_files_range
from store import (
    ensure_database_file_exists,
    initialize_database,
    create_cde_trials_table,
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
    # TODO[1](健壮性): 支持递归搜索与按时间/大小过滤；提供采样预览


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
                - save_dir: 解析结果保存目录（可选）
                - database_path: SQLite 数据库文件路径
                - create_if_not_exists: 如果数据库不存在是否创建
                - use_wal_mode: 是否启用 WAL 模式
                - delete_source_file: 是否删除原始文件
                - max_workers: 并发数（可选，默认根据 CPU 数计算）
            - 其他可能的配置项
    """
    # 步骤1: 从配置中读取解析配置字典
    parser_config = config.get("parser", {})

    # 步骤2: 检查是否启用解析任务（如果未启用则直接返回）
    if not parser_config.get("enabled", True):
        logger.info("解析任务已禁用，跳过执行")
        return

    # 步骤3: 从配置中读取解析目录、数据库路径、删除源文件标志和保存目录
    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")  # 可能是 None 或 Path 对象
    create_if_not_exists = parser_config.get("create_if_not_exists", True)
    use_wal_mode = parser_config.get("use_wal_mode", True)
    # TODO[2](配置): 校验 parser_dir/database_path/save_dir 可访问性与可写性

    # 步骤4: 验证必需路径（解析目录和数据库路径不能为空）
    if not parser_dir or not database_path:
        logger.error("解析目录或数据库路径不能为空")
        return

    # 步骤5: 设置解析路径和数据库路径变量
    parser_path = parser_dir
    database_path_obj = database_path
    database_path_str = str(database_path_obj)

    # 步骤6: 确保数据库文件/目录存在
    if not ensure_database_file_exists(database_path_obj, create_if_not_exists):
        return
    # TODO[3](健壮性): 记录数据库大小与磁盘剩余空间，避免写满

    # 步骤6.1: 初始化数据库连接并创建表结构
    db = initialize_database(database_path_obj, use_wal_mode)
    try:
        create_cde_trials_table(db)
        logger.info("数据库表结构初始化完成")
    finally:
        db.close()

    # 步骤7: 获取 HTML 文件列表（从解析目录中查找所有 .html 文件）
    file_list = get_html_files(parser_path)
    if file_list is None:
        return
    # TODO[4](性能): 大量文件时启用分批拉取与分阶段提交，降低内存峰值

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
        logger.info(
            f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"
        )
    else:
        max_workers = int(max_workers)
    # TODO[5](优化): 允许通过配置设置上限，并根据文件大小分桶调度

    # 步骤11: 确保 max_workers 至少为 1（防止无效值）
    if max_workers < 1:
        max_workers = 1

    # 步骤12: 记录并发处理信息（并发数量、平均分配、多余文件数量）
    logger.info(f"并发数量: {max_workers}")
    logger.info(f"平均每个任务处理: {total_files // max_workers} 个文件")
    logger.info(f"多余文件分配: {total_files % max_workers} 个")

    # 步骤13: 使用任务分配函数将文件列表分配给各个进程（索引从0开始）
    tasks = split_tasks(total_files, max_workers, start_index=0)
    # TODO[6](调度): 尝试按文件大小或修改时间做负载均衡切分

    # 步骤14: 构建任务参数列表（将 Path 对象转换为字符串以支持多进程序列化）
    file_list_str = [str(f) for f in file_list]
    save_dir_str = str(save_dir) if save_dir else None
    # 传递日志配置给子进程（将 Path 对象转换为字符串以支持序列化）
    log_config = config.get("log", {}).copy()
    if "log_dir" in log_config and isinstance(log_config["log_dir"], Path):
        log_config["log_dir"] = str(log_config["log_dir"])
    task_args = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            database_path_str,
            delete_source_file,
            save_dir_str,
            use_wal_mode,
            log_config,  # 传递日志配置
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 步骤15: 使用进程池执行任务（HTML 解析是 CPU 密集型任务，使用进程池而非线程池）
    results = run_with_process_pool(
        task_args,
        process_files_range,
        max_workers=max_workers,
        desc="解析 HTML 文件并写入数据库",
    )
    # TODO[7](健壮性): 支持失败重试批次与失败文件名单独重跑

    # 步骤16: 汇总所有进程的处理结果（统计成功和失败数量）
    total_success = sum(r.get("success_count", 0) for r in results)
    total_error = sum(r.get("error_count", 0) for r in results)
    # TODO[8](可观测性): 输出每秒解析速率与单文件平均耗时等指标

    # 步骤17: 记录最终处理统计信息（成功和失败数量）
    logger.info(f"处理完成: 成功 {total_success} 个，失败 {total_error} 个")

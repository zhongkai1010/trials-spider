"""运行数据解析任务模块"""

import logging
import os
import sys
from multiprocessing import cpu_count
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from tqdm import tqdm
from common.thread import split_tasks, run_with_process_pool

from spiders.cde.parser.task import process_files_range
from spiders.cde.parser.core.utils import (
    get_html_files,
    sort_file_list,
)
from spiders.cde.parser.core.log import (
    log_file_sorting,
    log_parser_dir,
    log_file_count,
    log_database_path,
    log_auto_workers,
    log_workers_count,
)
from store import (
    ensure_database_file_exists,
    initialize_database,
    create_cde_trials_table,
)

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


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
    sort_by = parser_config.get("sort_by", "name")
    sort_order = parser_config.get("sort_order", "asc")

    # 步骤4: 验证必需路径（解析目录和数据库路径不能为空）
    if not parser_dir or not database_path:
        logger.error("解析目录或数据库路径不能为空")
        return

    # 步骤5: 确保数据库文件/目录存在
    if not ensure_database_file_exists(database_path, create_if_not_exists):
        return

    # 步骤6: 初始化数据库连接并创建表结构
    database_path_str = str(database_path)
    db = initialize_database(database_path, use_wal_mode)
    try:
        create_cde_trials_table(db)
        logger.info("数据库表结构初始化完成")
    finally:
        db.close()

    # 步骤7: 获取 HTML 文件列表（从解析目录中查找所有 .html 文件）
    file_list = get_html_files(parser_dir)
    if file_list is None:
        return

    # 步骤7.0: 对文件列表进行排序（便于负载均衡）
    if sort_by and sort_by != "none":
        original_count = len(file_list)
        file_list = sort_file_list(file_list, sort_by, sort_order)
        log_file_sorting(sort_by, sort_order, original_count)

    # 步骤8: 记录文件信息（解析目录、文件数量、数据库路径）
    log_parser_dir(parser_dir)
    log_file_count(len(file_list))
    log_database_path(database_path_str)

    # 步骤9: 获取文件总数，如果为 0 则直接返回
    total_files_all = len(file_list)
    if total_files_all == 0:
        logger.info("没有文件需要处理")
        return

    # 步骤10: 计算并发数（如果未指定，则根据 CPU 核心数自动设置，HTML 解析是 CPU 密集型任务）
    max_workers = parser_config.get("max_workers")
    if max_workers is None:
        cpu_count_val = cpu_count()
        # HTML 解析是 CPU 密集型，默认使用 CPU 核心数
        max_workers = cpu_count_val
        log_auto_workers(cpu_count_val, max_workers)
    else:
        max_workers = int(max_workers)

    # 步骤11: 确保 max_workers 至少为 1（防止无效值）
    if max_workers < 1:
        max_workers = 1

    log_workers_count(max_workers)

    # 步骤12: 处理所有文件
    save_dir_str = str(save_dir) if save_dir else None
    file_list_str = [str(f) for f in file_list]
    tasks = split_tasks(total_files_all, max_workers, start_index=0)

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
            False,  # collect_failures 不再需要
        )
        for i, (start, end) in enumerate(tasks)
    ]

    total_success = 0
    total_error = 0
    processed_count = 0  # 已处理的文件数（用于进度条）

    # 步骤12.1: 创建进度条
    pbar = tqdm(
        total=total_files_all,
        desc="解析 HTML 文件并写入数据库",
        unit="文件",
        ncols=120,
        position=0,
        leave=True,
    )

    # 步骤12.2: 定义进度回调函数，用于实时更新进度条
    def update_progress(res: Dict):
        """进度回调函数，每次任务完成时调用"""
        nonlocal total_success, total_error, processed_count

        thread_id = res.get("thread_id", 0)
        start_idx = res.get("start_index", 0)
        end_idx = res.get("end_index", 0)
        success_count = res.get("success_count", 0)
        error_count = res.get("error_count", 0)
        total_processed = res.get("total_processed", 0)

        # 更新统计
        total_success += success_count
        total_error += error_count
        processed_count += total_processed

        # 计算剩余文件数
        remaining = total_files_all - processed_count

        # 更新进度条描述，显示线程信息、处理范围、当前进度、剩余文件数
        # 计算当前任务处理范围的文件数
        task_file_count = end_idx - start_idx + 1
        desc = (
            f"线程{thread_id} 范围[{start_idx}-{end_idx}]({task_file_count}个) "
            f"总进度:{processed_count}/{total_files_all} "
            f"剩余:{remaining}"
        )
        pbar.set_description(desc, refresh=False)

        # 更新进度条（根据实际处理的文件数更新）
        # 注意：由于是多进程，这里按任务完成时批量更新，而不是每个文件都更新
        # 但每个任务完成后会立即更新，所以进度条仍然是实时的
        pbar.update(total_processed)

        # 更新进度条后缀，显示成功/失败统计
        pbar.set_postfix_str(
            f"成功={total_success} 失败={total_error}",
            refresh=False,
        )

    try:
        # 步骤12.3: 使用公共方法执行任务，并传入进度回调函数
        # 注意：统计信息在 update_progress 回调中已更新，这里只需要执行任务
        run_with_process_pool(
            task_args,
            process_files_range,
            max_workers=max_workers,
            desc="解析 HTML 文件并写入数据库",
            show_progress=False,  # 使用自定义进度条，不使用内置的
            progress_callback=update_progress,
        )
    except KeyboardInterrupt:
        # 用户中断：记录日志并退出程序
        logger.warning("收到用户中断信号（Ctrl+C），正在停止解析任务...")
        logger.info(f"已处理: 成功 {total_success} 个，失败 {total_error} 个")
        pbar.close()
        raise SystemExit("用户中断解析任务")
    except SystemExit:
        # 系统退出：重新抛出，让上层处理
        logger.warning("解析任务被中断")
        pbar.close()
        raise
    except Exception as e:
        logger.error(f"处理文件时发生异常: {e}", exc_info=True)
        total_error = total_files_all
        pbar.close()
    finally:
        # 确保进度条被关闭
        if pbar:
            pbar.close()

    # 步骤13: 记录最终处理统计信息
    logger.info(f"处理完成: 成功 {total_success} 个，失败 {total_error} 个")

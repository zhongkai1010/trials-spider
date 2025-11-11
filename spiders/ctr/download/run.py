"""CHICTR 页面下载程序

从数据库中读取未解析的数据，下载详情页面源码并保存到本地。
"""

import os
import sys
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.log import setup_logger_from_config
from common.thread import split_tasks, run_with_thread_pool

from store import (
    get_ctr_trials_undownloaded_count,
    initialize_database,
)
from spiders.ctr.download.task import process_trials_range
from spiders.ctr.download.core.log import format_task_range, format_download_start
from spiders.ctr.download.core.constants import (
    BASE_URL,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)


def run(config: Dict):
    """运行下载任务

    从配置信息中读取下载任务配置，从数据库读取未解析的数据，
    使用多线程并发下载页面源码并保存到本地。

    Args:
        config: 配置信息字典，包含以下字段：
            - download: 下载任务配置字典
                - enabled: 是否启用
                - base_url: 基础URL
                - max_workers: 线程处理最多个数
                - download_path: 下载文件保存路径
                - database_path: 数据库文件路径
                - headless: 是否无头模式
                - slow_mo: 操作延迟（毫秒）
                - viewport_width: 视口宽度
                - viewport_height: 视口高度
                - user_agent: User-Agent（可选）
                - locale: 语言环境
                - timezone: 时区
                - permissions: 权限列表
    """
    # 初始化下载模块日志
    log_config = config.get("log", {})
    log_dir = log_config.get("log_dir")
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.download.run",
        default_log_filename="download.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.download.task",
        default_log_filename="download.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.download.page",
        default_log_filename="download.log",
        default_log_dir=log_dir,
    )

    # 创建 logger（统一在函数开头创建）
    logger = logging.getLogger(__name__)

    # 从配置中读取下载任务配置
    download_config = config.get("download", {})

    # 检查是否启用
    if not download_config.get("enabled", True):
        logger.info("下载任务已禁用，跳过执行")
        return

    # 获取路径（路径已在 config.py 中处理为绝对路径的 Path 对象）
    download_path = download_config.get("download_path")
    database_path = download_config.get("database_path")

    # 确保下载目录存在
    download_path.mkdir(parents=True, exist_ok=True)

    logger.info("=" * 60)
    logger.info("开始执行 CHICTR 页面下载任务")
    logger.info("=" * 60)
    logger.info(f"数据库路径: {database_path}")
    logger.info(f"下载保存路径: {download_path}")

    base_url = download_config.get("base_url", BASE_URL)
    max_workers = download_config.get("max_workers", 5)
    use_wal_mode = download_config.get("use_wal_mode", True)

    # 连接数据库，获取未下载的数据总数
    logger.info("连接数据库，获取未下载的数据总数...")
    db = initialize_database(str(database_path), use_wal_mode)

    try:
        total_count = get_ctr_trials_undownloaded_count(db)
        logger.info(f"找到 {total_count} 条未下载的数据")
    finally:
        db.close()

    # 如果没有需要下载的数据，提前结束
    if total_count == 0:
        logger.info("没有需要下载的数据，任务结束")
        return

    # 根据 max_workers 分配任务范围
    logger.info("分配任务范围...")
    tasks = split_tasks(total_count, max_workers, start_index=0)
    logger.info(f"任务分配：{len(tasks)} 个任务")
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(format_task_range(i, start, end, end - start))

    # 构建线程参数（end_index 不包含，所以用 end + 1）
    thread_args = [
        (start, end + 1, i + 1, str(database_path), base_url, download_path, config)
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用线程池执行任务
    logger.info(format_download_start(total_count, max_workers))
    logger.info("-" * 60)
    try:
        results = run_with_thread_pool(
            thread_args,
            process_trials_range,
            max_workers=max_workers,
            desc="下载页面",
            show_progress=True,
        )
    except SystemExit:
        logger.warning("下载任务被中断")
        raise  # 重新抛出，让上层处理
    except KeyboardInterrupt:
        logger.warning("下载任务被用户中断")
        raise SystemExit("用户中断下载任务")

    # 汇总统计结果
    total_success = sum(
        r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_processed = sum(
        r.get(RESULT_KEY_TOTAL_PROCESSED, 0) for r in results if isinstance(r, dict)
    )
    logger.info(
        f"下载任务完成统计: 总处理={total_processed}, 成功={total_success}, 失败={total_error}"
    )
    logger.info("-" * 60)
    logger.info("=" * 60)
    logger.info("CHICTR 页面下载任务执行完成")
    logger.info("=" * 60)

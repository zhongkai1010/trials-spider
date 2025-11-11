"""CHICTR 数据抓取程序

提供中国临床试验注册中心（CHICTR）网站的数据抓取功能，
支持多线程并发抓取、表格数据提取、数据库存储等功能。
"""

import os
import sys
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging
from tqdm import tqdm

from common.log import setup_logger_from_config
from common.thread import split_page_range, run_with_thread_pool

from store import create_ctr_trials_table, initialize_database
from spiders.ctr.scraper.task import process_pages_range

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def run(config: Dict):
    """运行抓取任务

    从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
    并显示处理进度和结果统计。

    Args:
        config: 配置信息字典，包含以下字段：
            - scraper: 抓取任务配置字典
                - enabled: 是否启用
                - start_page: 起始页数
                - end_page: 结束页数
                - max_workers: 线程处理最多个数
                - database_path: 数据库文件路径
                - base_url: 基础URL
                - use_wal_mode: 是否启用 WAL 模式
                - headless: 是否无头模式
                - slow_mo: 操作延迟（毫秒）
                - viewport_width: 视口宽度
                - viewport_height: 视口高度
                - user_agent: User-Agent（可选）
                - locale: 语言环境
                - timezone: 时区
                - permissions: 权限列表
    """
    # 初始化抓取模块日志
    log_config = config.get("log", {})
    log_dir = log_config.get("log_dir")
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.scraper.run",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.scraper.browser",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.scraper.page",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )
    setup_logger_from_config(
        config=config,
        logger_name="spiders.ctr.scraper.data",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )

    # 检查是否启用
    scraper_config = config.get("scraper", {})
    if not scraper_config.get("enabled", True):
        logger.info("抓取任务已禁用，跳过执行")
        return

    logger.info("=" * 60)
    logger.info("开始执行 CHICTR 数据抓取任务")
    logger.info("=" * 60)

    # 从配置中读取抓取任务配置
    scraper_config = config.get("scraper", {})
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)
    from spiders.ctr.scraper.constants import (
        BASE_URL,
        RESULT_KEY_SUCCESS_COUNT,
        RESULT_KEY_ERROR_COUNT,
        RESULT_KEY_TOTAL_PROCESSED,
    )

    base_url = scraper_config.get("base_url", BASE_URL)
    use_wal_mode = scraper_config.get("use_wal_mode", True)

    logger.info(
        f"配置参数: start_page={start_page}, end_page={end_page}, max_workers={max_workers}"
    )
    logger.info(f"基础URL: {base_url}")

    # 获取数据库路径（路径已在 config.py 中处理为绝对路径的 Path 对象）
    database_path = scraper_config.get("database_path")
    logger.info(f"数据库路径: {database_path}")

    # 确保数据库文件的父目录存在
    database_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建数据库连接并初始化表结构（如果不存在）
    logger.info("初始化数据库连接和表结构...")
    try:
        # 使用统一的数据库初始化函数（创建连接、设置 busy_timeout、启用 WAL 模式）
        db = initialize_database(str(database_path), use_wal_mode)
        logger.info("数据库连接初始化完成")

        # 创建表（如果不存在）
        create_ctr_trials_table(db)
        logger.info("数据库表结构初始化完成")
        db.close()
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        return

    # 使用新函数按起始页和结束页分配任务
    logger.info("开始分配任务...")
    tasks = split_page_range(start_page, end_page, max_workers)
    total_pages = end_page - start_page + 1
    logger.info(f"总页面数: {total_pages}")
    logger.info(f"任务分配: {len(tasks)} 个任务")
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(f"  任务 {i}: 第 {start} 页到第 {end} 页")

    # 创建页面总数进度条（用于显示所有页面的处理进度）
    # 注意：tqdm 在多线程环境下是线程安全的，可以直接共享使用
    pages_pbar = tqdm(
        total=total_pages,
        desc="CTR抓取任务页面处理",
        unit="页",
        ncols=100,
        position=0,
        leave=True,
    )

    # 构建线程参数，传入配置信息和进度条
    thread_args = [
        (start, end, i + 1, str(database_path), base_url, config, pages_pbar)
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用线程池执行任务（只使用页面级别的进度条）
    logger.info("开始执行抓取任务...")
    logger.info("-" * 60)
    try:
        results = run_thread_pool_tasks(
            thread_args,
            process_pages_range,
            max_workers=max_workers,
            desc="CTR抓取任务",
            show_progress=False,  # 不使用任务级别的进度条，只使用页面级别的进度条
        )
    finally:
        # 关闭页面进度条
        pages_pbar.close()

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
        f"抓取任务完成统计: 总处理={total_processed}, 成功={total_success}, 失败={total_error}"
    )
    logger.info("-" * 60)
    logger.info("=" * 60)
    logger.info("CHICTR 数据抓取任务执行完成")
    logger.info("=" * 60)

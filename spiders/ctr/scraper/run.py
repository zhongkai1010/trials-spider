"""CHICTR 数据抓取程序

提供中国临床试验注册中心（CHICTR）网站的数据抓取功能，
支持多线程并发抓取、表格数据提取、数据库存储等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.log import setup_logger_from_config
from common.sqlite import SQLiteClient
from common.thread import calculate_page_range_tasks, run_thread_pool_tasks

from spiders.ctr.scraper.check import validate_scraper_params
from spiders.ctr.scraper.store import create_chictr_trials_table_if_not_exists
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
                - start_page: 起始页数
                - end_page: 结束页数
                - max_workers: 线程处理最多个数
                - database_path: 数据库文件路径
                - base_url: 基础URL
                - create_if_not_exists: 如果数据库不存在是否创建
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
    # 根据配置初始化 logger
    ctr_dir = Path(__file__).parent.parent
    default_log_dir = ctr_dir / "logs"
    setup_logger_from_config(
        config=config,
        logger_name=__name__,
        default_log_filename="scraper.log",
        default_log_dir=default_log_dir,
    )

    logger.info("=" * 60)
    logger.info("开始执行 CHICTR 数据抓取任务")
    logger.info("=" * 60)

    # 从配置中读取抓取任务配置（配置已在主函数中验证）
    scraper_config = config.get("scraper", {})
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)
    base_url = scraper_config.get(
        "base_url", "https://www.chictr.org.cn/searchproj.html"
    )
    create_if_not_exists = scraper_config.get("create_if_not_exists", True)
    use_wal_mode = scraper_config.get("use_wal_mode", True)

    logger.info(
        f"配置参数: start_page={start_page}, end_page={end_page}, max_workers={max_workers}"
    )
    logger.info(f"基础URL: {base_url}")

    # 验证配置参数并获取解析后的数据库路径
    logger.info("开始验证配置参数...")
    is_valid, error_msg, database_path_str = validate_scraper_params(config, ctr_dir)
    if not is_valid:
        logger.error(f"配置验证失败: {error_msg}")
        logger.error("终止执行")
        return

    logger.info("配置参数验证通过")
    database_path = Path(database_path_str)
    logger.info(f"数据库路径: {database_path_str}")

    # 检查数据库是否存在，如果不存在则创建
    logger.info("检查数据库文件...")
    db_exists = database_path.exists()
    if db_exists:
        logger.info(f"数据库文件已存在: {database_path_str}")
    else:
        if create_if_not_exists:
            logger.info("数据库文件不存在，正在创建...")
            # 确保数据库文件的父目录存在
            database_path.parent.mkdir(parents=True, exist_ok=True)
            logger.info(f"已创建数据库目录: {database_path.parent}")
        else:
            logger.error("数据库文件不存在且 create_if_not_exists=False，终止执行")
            return

    # 创建数据库连接并初始化表结构（如果不存在）
    logger.info("初始化数据库连接和表结构...")
    try:
        db = SQLiteClient(database_path_str)
        # 设置 busy_timeout 以处理并发锁定
        db.conn.execute("PRAGMA busy_timeout = 30000")
        logger.info("已设置数据库 busy_timeout = 30000")

        # 如果配置了 WAL 模式，启用它
        if use_wal_mode:
            db.execute_and_commit("PRAGMA journal_mode=WAL")
            logger.info("已启用 WAL 模式")
        else:
            logger.info("未启用 WAL 模式")

        # 创建表（如果不存在）
        create_chictr_trials_table_if_not_exists(db)
        logger.info("数据库表结构初始化完成")
        db.close()
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        return

    # 使用新函数按起始页和结束页分配任务
    logger.info("开始分配任务...")
    tasks = calculate_page_range_tasks(start_page, end_page, max_workers)
    total_pages = end_page - start_page + 1
    logger.info(f"总页面数: {total_pages}")
    logger.info(f"任务分配: {len(tasks)} 个任务")
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(f"  任务 {i}: 第 {start} 页到第 {end} 页")

    # 构建线程参数，传入配置信息
    thread_args = [
        (start, end, i + 1, database_path_str, base_url, config)
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用线程池执行任务
    logger.info("开始执行抓取任务...")
    logger.info("-" * 60)
    run_thread_pool_tasks(
        thread_args,
        process_pages_range,
        max_workers=max_workers,
        desc="抓取 CHICTR 数据",
    )
    logger.info("-" * 60)
    logger.info("=" * 60)
    logger.info("CHICTR 数据抓取任务执行完成")
    logger.info("=" * 60)

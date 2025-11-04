"""CHICTR 页面下载程序

从数据库中读取未解析的数据，下载详情页面源码并保存到本地。
"""

import os
import sys
from pathlib import Path
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.file import get_full_path
from common.log import setup_logger_from_config
from common.sqlite import SQLiteClient
from common.thread import calculate_thread_tasks, run_thread_pool_tasks

from spiders.ctr.download.store import get_chictr_trials_unparsed_count
from spiders.ctr.download.task import process_trials_range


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
                - save_path: 保存路径（如果为空则使用 download_path）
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
    # 根据配置初始化 logger
    from pathlib import Path as PathLib

    ctr_dir = PathLib(__file__).parent.parent
    default_log_dir = ctr_dir / "logs"
    setup_logger_from_config(
        config=config,
        logger_name=__name__,
        default_log_filename="download.log",
        default_log_dir=default_log_dir,
    )

    logger = logging.getLogger(__name__)

    logger.info("=" * 60)
    logger.info("开始执行 CHICTR 页面下载任务")
    logger.info("=" * 60)

    # 从配置中读取下载任务配置
    download_config = config.get("download", {})
    base_url = download_config.get(
        "base_url", "https://www.chictr.org.cn/showproj.html"
    )
    max_workers = download_config.get("max_workers", 5)

    # 获取数据库文件路径
    database_path_str = download_config.get("database_path", "")
    if database_path_str:
        database_path = get_full_path(database_path_str)
    else:
        # 如果配置为空，使用默认数据库路径
        database_path = ctr_dir / "database.db"

    database_path_str = str(database_path)
    logger.info(f"数据库路径: {database_path_str}")

    # 获取下载保存路径
    download_path_str = download_config.get("download_path", "")
    save_path_str = download_config.get("save_path", "")
    if save_path_str:
        download_path = get_full_path(save_path_str)
    elif download_path_str:
        download_path = get_full_path(download_path_str)
    else:
        # 如果配置为空，使用默认路径
        download_path = ctr_dir / "download"

    # 确保下载目录存在
    download_path.mkdir(parents=True, exist_ok=True)
    logger.info(f"下载保存路径: {download_path}")

    # 连接数据库，获取未解析的数据总数
    logger.info("连接数据库，获取未解析的数据总数...")
    db = SQLiteClient(database_path_str)
    db.conn.execute("PRAGMA busy_timeout = 30000")

    try:
        total_count = get_chictr_trials_unparsed_count(db)
        logger.info(f"找到 {total_count} 条未解析的数据")
    finally:
        db.close()

    if total_count == 0:
        logger.info("没有需要下载的数据，任务结束")
        return

    # 根据 max_workers 分配任务范围
    logger.info("分配任务范围...")
    tasks = calculate_thread_tasks(total_count, max_workers, start_index=0)
    logger.info(f"任务分配：{len(tasks)} 个任务")
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(f"  任务 {i}: 索引 {start} 到 {end - 1} (共 {end - start} 条)")

    # 构建线程参数（end_index 不包含，所以用 end + 1）
    thread_args = [
        (start, end + 1, i + 1, database_path_str, base_url, download_path, config)
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用线程池执行任务
    logger.info(f"开始下载任务，共 {total_count} 条数据，使用 {max_workers} 个线程...")
    logger.info("-" * 60)
    run_thread_pool_tasks(
        thread_args,
        process_trials_range,
        max_workers=max_workers,
        desc="下载 CHICTR 页面",
    )
    logger.info("-" * 60)
    logger.info("=" * 60)
    logger.info("CHICTR 页面下载任务执行完成")
    logger.info("=" * 60)

"""CDE 数据抓取程序

从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
并显示处理进度和结果统计。
"""

import os
import sys
from pathlib import Path
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.thread import calculate_page_range_tasks, run_thread_pool_tasks

from spiders.cde.scraper.task import process_pages_range
from spiders.cde.scraper.utils import (
    format_avg_pages_per_thread,
    format_extra_pages,
    format_task_range,
)

# isort: on

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def run(config: Dict):
    """运行抓取任务

    从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
    并显示处理进度和结果统计。

    Args:
        config: 配置信息字典，包含以下字段：
            - log: 日志配置字典
            - scraper: 抓取任务配置字典
                - enabled: 是否启用抓取任务
                - start_page: 起始页数
                - end_page: 结束页数
                - max_workers: 线程处理最多个数
                - target_url: 目标URL（可选）
                - save_dir: 保存目录
                - request_delay: 请求延迟（毫秒）
                - page_timeout: 页面超时（秒）
                - headless: 是否无头模式
                - slow_mo: 操作延迟（毫秒）
                - viewport_width: 视口宽度
                - viewport_height: 视口高度
                - user_agent: User-Agent（可选）
                - locale: 语言环境
                - timezone: 时区
                - permissions: 权限列表
                - browser相关配置（视口、User-Agent、语言环境、时区、权限等）
    """
    # 步骤1: 从配置中读取抓取任务配置字典
    scraper_config = config.get("scraper", {})

    # 步骤2: 检查是否启用抓取任务（如果未启用则直接返回）
    if not scraper_config.get("enabled", True):
        logger.info("抓取任务已禁用，跳过执行")
        return

    # 步骤3: 从配置中读取起始页、结束页和最大线程数
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 100)
    max_workers = scraper_config.get("max_workers", 5)

    # 步骤4: 计算总页面数（用于后续统计和任务分配）
    total_pages = end_page - start_page + 1

    # 步骤5: 使用任务分配函数按起始页和结束页将页面范围分配给各个线程
    tasks = calculate_page_range_tasks(start_page, end_page, max_workers)

    # 步骤6: 记录任务执行前的统计信息（总页面数、线程数量、平均分配情况等）
    logger.info(f"总页面数: {total_pages}")
    logger.info(f"线程数量: {max_workers}")
    logger.info(format_avg_pages_per_thread(total_pages, max_workers))
    logger.info(format_extra_pages(total_pages, max_workers))

    # 步骤7: 记录文件保存路径（路径已在 config.py 中处理为绝对路径的 Path 对象）
    save_dir = scraper_config.get("save_dir")
    logger.info(f"文件保存路径: {save_dir}")

    # 步骤8: 记录每个线程的任务分配详情（起始页、结束页、页面数量）
    logger.info("任务分配详情：")
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(format_task_range(i, start, end, end - start + 1))
    logger.info("开始执行抓取任务...")

    # 步骤9: 构建线程参数列表，每个线程接收（起始页、结束页、线程ID、完整配置）
    thread_args = [(start, end, i + 1, config) for i, (start, end) in enumerate(tasks)]

    # 步骤10: 使用线程池执行任务，并发执行所有线程的页面抓取工作
    run_thread_pool_tasks(
        thread_args,
        process_pages_range,
        max_workers=max_workers,
    )

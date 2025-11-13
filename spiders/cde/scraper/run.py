"""CDE 数据抓取程序

从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
并显示处理进度和结果统计。
"""

import os
import sys
from typing import Dict

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging
from tqdm import tqdm
import threading
import time

from common.thread import split_page_range, run_with_thread_pool

from spiders.cde.scraper.task import process_pages_range
from spiders.cde.scraper.core.utils import update_pbar_postfix

# isort: on

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def run(config: Dict):
    """运行抓取任务

    从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
    并显示处理进度和结果统计。

    Args:
        config: 配置信息字典
    """
    # 步骤1: 从配置中读取抓取任务配置字典
    scraper_config = config.get("scraper", {})

    # 步骤2: 检查是否启用抓取任务
    if not scraper_config.get("enabled", True):
        logger.info("抓取任务已禁用，跳过执行")
        return

    # 步骤3: 从配置中读取任务参数
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 100)
    max_workers = scraper_config.get("max_workers", 5)
    save_dir = scraper_config.get("save_dir")
    total_pages = end_page - start_page + 1

    # 定义批处理大小
    BATCH_SIZE = 1000

    # 步骤4: 记录任务执行前的总体信息
    logger.info(f"总页面数: {total_pages} (从 {start_page} 到 {end_page})")
    logger.info(f"线程数量: {max_workers}")
    logger.info(f"文件保存路径: {save_dir}")
    logger.info(f"批处理大小: {BATCH_SIZE}")

    # 步骤5: 创建共享资源：进度条、统计字典、锁和关闭事件
    pages_pbar = tqdm(
        total=total_pages,
        desc="CDE抓取任务页面处理",
        unit="页",
        ncols=100,
        position=0,
        leave=True,
    )
    stats = {"success": 0, "fail": 0, "skip": 0, "start_time": time.time()}
    pbar_lock = threading.Lock()
    shutdown_event = threading.Event()

    # 初始化一次后缀
    update_pbar_postfix(pages_pbar, stats, pbar_lock)

    all_results = []
    try:
        # 步骤6: 按批次处理所有页面
        for batch_start in range(start_page, end_page + 1, BATCH_SIZE):
            batch_end = min(batch_start + BATCH_SIZE - 1, end_page)
            logger.info(f"开始处理批次: {batch_start} - {batch_end}")

            # 为当前批次分配任务
            tasks = split_page_range(batch_start, batch_end, max_workers)
            thread_args = [
                (s, e, i + 1, config, pages_pbar, stats, pbar_lock, shutdown_event)
                for i, (s, e) in enumerate(tasks)
            ]

            # 执行当前批次的任务
            batch_results = run_with_thread_pool(
                thread_args,
                process_pages_range,
                max_workers=max_workers,
                desc=f"批次 {batch_start}-{batch_end}",
                show_progress=False,
            )
            if batch_results:
                all_results.extend(batch_results)

            # 如果收到中断信号，则停止处理后续批次
            if shutdown_event.is_set():
                logger.warning("检测到中断信号，停止处理后续批次。")
                break

    except KeyboardInterrupt:
        # 用户中断：设置关闭事件并记录日志
        logger.warning("收到用户中断信号，正在通知所有线程停止...")
        shutdown_event.set()
        # 等待线程池优雅关闭

    finally:
        # 步骤7: 关闭页面进度条并汇总最终统计
        pages_pbar.close()
        if all_results:
            total_success = sum(r.get("success_count", 0) for r in all_results if isinstance(r, dict))
            total_fail = sum(r.get("fail_count", 0) for r in all_results if isinstance(r, dict))
            total_processed = sum(r.get("total_processed", 0) for r in all_results if isinstance(r, dict))
            
            logger.info(
                f"抓取任务汇总统计: 成功={total_success} 失败={total_fail} "
                f"总处理={total_processed}/{total_pages}"
            )
            if total_success + total_fail != total_processed:
                logger.warning(
                    f"统计对账异常: 成功({total_success}) + 失败({total_fail}) != 总处理({total_processed})"
                )
        else:
            # 如果没有结果，使用共享统计（作为后备）
            logger.info(
                f"抓取任务统计: 成功={stats.get('success', 0)} "
                f"失败={stats.get('fail', 0)} 跳过={stats.get('skip', 0)}"
            )

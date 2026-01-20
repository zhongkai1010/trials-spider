"""CDE 数据抓取 worker 模块

提供统一的 worker_scraper：加载配置 -> 获取总页数 -> 拆分任务 -> 线程池执行 -> 返回统计。
"""

from pathlib import Path
from typing import Any, Dict

from common.thread import split_tasks
from configparser import ConfigParser

from utils.browser import get_total_pages
from utils.config import load_scraper_config
from utils.tasks import run_scraper_tasks


def worker_scraper(
    logger: Any,
    config: ConfigParser,
) -> Dict[str, Any]:
    """CDE 数据抓取 worker：加载配置 -> 获取总页数 -> 拆分任务 -> 线程池执行 -> 返回统计。"""
    cfg = load_scraper_config(config)

    logger.info("步骤1: 配置加载")
    logger.info(
        "  浏览器配置: headless=%s, viewport=%dx%d, timeout=%dms",
        cfg.browser_config.get("headless"),
        cfg.browser_config.get("viewport_width"),
        cfg.browser_config.get("viewport_height"),
        cfg.browser_config.get("page_timeout"),
    )
    logger.info("  目标URL: %s", cfg.url)
    logger.info("  线程数: %d", cfg.thread_count)
    logger.info("  保存目录: %s", cfg.save_dir)
    logger.info(
        "  浏览器池大小: %d，重试 network=%d page_load=%d element=%d，断路器=%d",
        cfg.browser_pool_size,
        cfg.retry_policy.network_max_retries,
        cfg.retry_policy.page_load_max_retries,
        cfg.retry_policy.element_max_retries,
        cfg.retry_policy.circuit_breaker_threshold,
    )

    total_pages = get_total_pages(cfg.url, cfg.browser_config, logger)
    if total_pages <= 0:
        logger.error("步骤2失败: 无法获取总页数，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("步骤2: 获取总页数，总页数 = %d", total_pages)

    task_ranges = split_tasks(total_pages, cfg.thread_count, start_index=1)
    logger.info(
        "步骤3: 任务范围计算，线程数 = %d，总页数 = %d，共 %d 个任务",
        cfg.thread_count,
        total_pages,
        len(task_ranges),
    )

    save_dir_path = Path(cfg.save_dir)
    stats = run_scraper_tasks(
        task_ranges,
        cfg.url,
        cfg.browser_config,
        save_dir_path,
        logger,
        cfg.thread_count,
        cfg.browser_pool_size,
        cfg.retry_policy,
        config,
    )

    logger.info(
        "步骤4: 线程池任务执行，总处理 = %d，成功 = %d，失败 = %d",
        stats["total_processed"],
        stats["total_success"],
        stats["total_error"],
    )

    return {
        "ok": True,
        "total": total_pages,
        "inserted": stats["total_success"],
        "skipped": 0,
        "error": stats["total_error"],
    }

"""CDE 数据抓取页面处理模块

提供单个页面的处理逻辑，包括页面打开、文件保存等。
"""

import os
import sys
import time
import threading
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from spiders.cde.scraper.core.log import format_page_error, format_page_saved
from spiders.cde.scraper.core.utils import get_filename, save_page

logger = logging.getLogger(__name__)


def process_single_page(
    page: Page,
    page_num: int,
    save_dir: Path,
    thread_id: int,
    start_page: int,
    end_page: int,
    page_timeout: int,
    filename_retry_limit: int = 3,
    shutdown_event: Optional[threading.Event] = None,
) -> bool:
    """
    处理单个页面（提取文件名、保存文件）

    Args:
        page: Playwright 页面对象
        page_num: 当前页面号
        save_dir: 保存目录路径（Path 对象）
        thread_id: 线程ID
        start_page: 起始页面号（用于日志）
        end_page: 结束页面号（用于日志）
        page_timeout: 页面超时时间（毫秒）
        filename_retry_limit: 获取文件名的最大重试次数
        shutdown_event: 关闭事件（可选），用于在处理中断任务

    Returns:
        bool: 是否成功处理
    """
    try:
        # 步骤1: 设置页面超时时间
        if shutdown_event and shutdown_event.is_set():
            raise KeyboardInterrupt("接收到中断信号，停止页面处理")
        page.set_default_timeout(page_timeout)

        # 步骤2: 尝试获取文件名，失败时刷新页面并重试
        filename = ""
        retry_limit = max(1, int(filename_retry_limit))
        for attempt in range(1, retry_limit + 1):
            if shutdown_event and shutdown_event.is_set():
                raise KeyboardInterrupt("接收到中断信号，停止获取文件名")
            filename = get_filename(page)
            if filename:
                break

            logger.warning(
                f"线程 {thread_id} 第 {attempt} 次尝试获取第 {page_num} 页文件名失败，准备刷新页面重试"
            )

            if attempt < retry_limit:
                try:
                    if shutdown_event and shutdown_event.is_set():
                        raise KeyboardInterrupt("接收到中断信号，停止页面刷新")
                    page.reload(wait_until="networkidle", timeout=page_timeout)
                    page.wait_for_load_state("networkidle")
                    time.sleep(1)
                except Exception as reload_error:
                    logger.warning(
                        f"线程 {thread_id} 刷新第 {page_num} 页时出错: {reload_error}"
                    )
            else:
                logger.error(
                    f"线程 {thread_id} 多次刷新仍未获取到第 {page_num} 页文件名，放弃处理"
                )
                return False

        # 步骤3: 保存页面内容到文件
        if shutdown_event and shutdown_event.is_set():
            raise KeyboardInterrupt("接收到中断信号，停止页面保存")
        filepath = save_page(
            page,
            filename,
            save_dir,
        )

        # 步骤4: 确保 filepath 是绝对路径（用于日志记录）
        filepath_abs = str(Path(filepath).resolve())

        # 步骤5: 记录页面保存成功的日志信息（使用绝对路径）
        logger.info(
            format_page_saved(thread_id, start_page, end_page, page_num, filepath_abs)
        )

        return True

    except (TimeoutError, RuntimeError, ValueError) as e:
        # 捕获页面处理异常，记录错误日志
        logger.error(format_page_error(thread_id, page_num, e))
        return False

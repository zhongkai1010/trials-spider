"""页面操作工具模块

提供页面导航、翻页、文件名提取等功能。
"""

import logging
import threading
import time
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page  # type: ignore

from utils.file import get_filename, save_page
from utils.log import (
    format_page_save_success,
    format_page_process_success,
    format_page_process_error,
)
from utils.constants import (
    DEFAULT_PAGE_NAVIGATION_TIMEOUT,
    PAGE_REFRESH_STABILIZE_DELAY,
    RETRY_WAIT_INTERVAL,
)


def _check_shutdown(shutdown_event: Optional[threading.Event]) -> None:
    """
    检查是否收到关闭信号，如果收到则抛出 KeyboardInterrupt。

    Args:
        shutdown_event: 关闭事件（可选）

    Raises:
        KeyboardInterrupt: 如果收到关闭信号
    """
    if shutdown_event and shutdown_event.is_set():
        raise KeyboardInterrupt("接收到中断信号")


def _reload_page_with_retry(
    page: Page,
    page_timeout: int,
    logger: logging.Logger,
    shutdown_event: Optional[threading.Event],
    error_context: str = "",
) -> None:
    """
    刷新页面并等待加载完成（带错误处理）。

    Args:
        page: Playwright 页面对象
        page_timeout: 页面超时时间（毫秒）
        logger: 日志对象
        shutdown_event: 关闭事件（可选）
        error_context: 错误上下文信息（用于日志）

    Raises:
        KeyboardInterrupt: 如果收到关闭信号
        Exception: 如果刷新失败
    """
    _check_shutdown(shutdown_event)
    page.reload(wait_until="networkidle", timeout=page_timeout)
    page.wait_for_load_state("networkidle")
    _check_shutdown(shutdown_event)
    time.sleep(PAGE_REFRESH_STABILIZE_DELAY)


def navigate_to_detail_page(
    page: Page, target_url: str, logger: logging.Logger
) -> Page:
    """
    访问目标网站，导航到详情页。

    Args:
        page: Playwright 页面对象
        target_url: 目标网站的URL
        logger: 日志对象

    Returns:
        Page: 详情页页面对象

    Raises:
        Exception: 如果导航失败，抛出异常
    """
    try:
        # 访问目标网站
        page.goto(
            target_url,
            wait_until="networkidle",
            timeout=DEFAULT_PAGE_NAVIGATION_TIMEOUT,
        )
        page.wait_for_load_state("networkidle")
        # 导航成功，返回页面对象
        return page
    except Exception as e:
        logger.error("导航到 %s 失败: %s", target_url, e)
        raise Exception(f"导航到 {target_url} 失败: {e}") from e


def go_to_next_trial(
    page: Page,
    page_num: int,
    logger: logging.Logger,
    max_retries: int = 10,
    max_refresh_retries: int = 2,
    shutdown_event: Optional[threading.Event] = None,
) -> None:
    """
    跳转到指定的试验页面。

    本函数通过调用页面上的 JavaScript 函数 `gotopage()` 来跳转到指定页面。
    如果函数不存在或执行失败，会尝试刷新页面并重试。

    Args:
        page: Playwright 页面对象
        page_num: 目标页面序号
        logger: 日志对象
        max_retries: 最大重试次数（默认 10，应与配置文件 [retry] max_retries 保持一致）
        max_refresh_retries: 最大刷新重试次数（默认 2，应与配置文件 [retry] max_refresh_retries 保持一致）
        shutdown_event: 优雅退出的事件（可选），用于响应中断信号

    Raises:
        Exception: 如果所有重试策略都失败，抛出异常
        KeyboardInterrupt: 如果接收到中断信号

    Note:
        - 默认值仅作为后备值，实际使用时应该从配置文件中读取并传递
        - 默认值应该与 config.ini 中 [retry] 部分的默认值保持一致
    """
    refresh_count = 0  # 刷新重试次数

    for retry in range(max_retries):
        _check_shutdown(shutdown_event)

        try:
            # 检查 gotopage 函数是否存在
            result = page.evaluate("typeof gotopage !== 'undefined'")
            if result:
                # 执行 gotopage(page_num) 脚本
                page.evaluate(f"gotopage({page_num})")
                # 成功执行，重置刷新计数
                refresh_count = 0
                break
            else:
                # gotopage 函数不存在
                if retry < max_retries - 1:
                    # 尝试刷新页面（最多刷新 max_refresh_retries 次）
                    if refresh_count < max_refresh_retries:
                        try:
                            logger.warning(
                                "尝试 %s/%s: gotopage 函数未找到，刷新页面后重试...",
                                retry + 1,
                                max_retries,
                            )
                            _reload_page_with_retry(
                                page,
                                DEFAULT_PAGE_NAVIGATION_TIMEOUT,
                                logger,
                                shutdown_event,
                            )
                            refresh_count += 1
                            continue  # 刷新后立即重试，不增加 retry 计数
                        except KeyboardInterrupt:
                            raise
                        except Exception as reload_error:
                            logger.warning(
                                "刷新页面失败: %s，继续等待...", reload_error
                            )
                    # 如果已经刷新过或刷新失败，等待后重试
                    _check_shutdown(shutdown_event)
                    time.sleep(RETRY_WAIT_INTERVAL)
                else:
                    raise Exception("gotopage 函数未在页面上找到")
        except Exception as e:
            # 执行 gotopage 失败
            if retry < max_retries - 1:
                # 尝试刷新页面（最多刷新 max_refresh_retries 次）
                if refresh_count < max_refresh_retries:
                    try:
                        logger.warning(
                            "尝试 %s/%s: %s, 刷新页面后重试...",
                            retry + 1,
                            max_retries,
                            e,
                        )
                        _reload_page_with_retry(
                            page,
                            DEFAULT_PAGE_NAVIGATION_TIMEOUT,
                            logger,
                            shutdown_event,
                        )
                        refresh_count += 1
                        continue  # 刷新后立即重试，不增加 retry 计数
                    except KeyboardInterrupt:
                        raise
                    except Exception as reload_error:
                        logger.warning("刷新页面失败: %s，继续等待...", reload_error)
                # 如果已经刷新过或刷新失败，等待后重试
                logger.warning(
                    "尝试 %s/%s: %s, 等待后重试...", retry + 1, max_retries, e
                )
                _check_shutdown(shutdown_event)
                time.sleep(RETRY_WAIT_INTERVAL)
            else:
                raise Exception(f"无法调用 gotopage({page_num}): {e}") from e

    # 等待页面加载完成
    _check_shutdown(shutdown_event)
    page.wait_for_load_state("networkidle")
    _check_shutdown(shutdown_event)
    time.sleep(PAGE_REFRESH_STABILIZE_DELAY)


def process_single_page(
    page: Page,
    page_num: int,
    save_dir: Path,
    worker_id: int,
    start_index: int,
    end_index: int,
    page_timeout: int,
    logger: logging.Logger,
    filename_retry_limit: int = 3,
    shutdown_event: Optional[threading.Event] = None,
) -> bool:
    """
    处理单个页面（提取文件名、保存文件）。

    本函数负责处理单个页面的完整流程：
    1. 设置页面超时时间
    2. 尝试获取文件名（支持重试机制）
    3. 保存页面内容到文件
    4. 记录处理结果日志

    Args:
        page: Playwright 页面对象
        page_num: 当前页面号
        save_dir: 保存目录路径（Path 对象）
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_timeout: 页面超时时间（毫秒）
        logger: 日志对象
        filename_retry_limit: 获取文件名的最大重试次数（默认 3，应与配置文件 [retry] filename_retry_limit 保持一致）
        shutdown_event: 关闭事件（可选），用于在处理中断任务

    Returns:
        bool: 是否成功处理。True 表示成功，False 表示失败（如无法获取文件名）

    Raises:
        KeyboardInterrupt: 当接收到中断信号时抛出

    Note:
        - 默认值仅作为后备值，实际使用时应该从配置文件中读取并传递
        - 默认值应该与 config.ini 中 [retry] 部分的默认值保持一致
    """
    try:
        # 步骤1: 设置页面超时时间
        _check_shutdown(shutdown_event)
        page.set_default_timeout(page_timeout)

        # 步骤2: 尝试获取文件名，失败时刷新页面并重试
        filename = ""
        retry_limit = max(1, int(filename_retry_limit))
        for attempt in range(1, retry_limit + 1):
            _check_shutdown(shutdown_event)
            filename = get_filename(page)
            if filename:
                break

            logger.warning(
                "线程 %s 范围[%s-%s] 第 %s 次尝试获取第 %s 页文件名失败，准备刷新页面重试",
                worker_id,
                start_index,
                end_index,
                attempt,
                page_num,
            )

            if attempt < retry_limit:
                try:
                    _reload_page_with_retry(page, page_timeout, logger, shutdown_event)
                except KeyboardInterrupt:
                    raise
                except Exception as reload_error:
                    logger.warning(
                        "线程 %s 范围[%s-%s] 刷新第 %s 页时出错: %s",
                        worker_id,
                        start_index,
                        end_index,
                        page_num,
                        reload_error,
                    )
            else:
                logger.error(
                    "线程 %s 范围[%s-%s] 多次刷新仍未获取到第 %s 页文件名，放弃处理",
                    worker_id,
                    start_index,
                    end_index,
                    page_num,
                )
                return False

        # 步骤3: 保存页面内容到文件
        _check_shutdown(shutdown_event)
        filepath = save_page(page, filename, save_dir)

        # 步骤4: 确保 filepath 是绝对路径（用于日志记录）
        filepath_abs = str(Path(filepath).resolve())

        # 步骤5: 记录页面保存成功的日志信息（使用绝对路径）
        logger.info(
            format_page_save_success(
                worker_id, start_index, end_index, page_num, filepath_abs
            )
        )
        logger.info(
            format_page_process_success(worker_id, start_index, end_index, page_num)
        )

        return True

    except (TimeoutError, RuntimeError, ValueError) as e:
        # 捕获页面处理异常，记录错误日志
        logger.error(
            format_page_process_error(worker_id, start_index, end_index, page_num, e)
        )
        return False

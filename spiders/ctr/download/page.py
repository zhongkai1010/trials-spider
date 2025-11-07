"""CHICTR 下载页面处理模块

提供页面下载、保存等功能。
"""

import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, List, Literal, Tuple

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import validate_url, build_safe_url
from common.sqlite import SQLiteClient

from spiders.ctr.download.log import format_download_error
from spiders.ctr.download.constants import (
    FILE_EXTENSION_HTML,
    URL_PARAM_PROJ,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    DEFAULT_PAGE_LOAD_STRATEGY,
    SCRIPT_TAG_PATTERN,
)
from spiders.ctr.scraper.error import (
    is_ignorable_exception,
    log_exception_details,
)

logger = logging.getLogger(__name__)


def filter_script_tags(content: str) -> str:
    """过滤掉 HTML 中的 script 标签

    Args:
        content: 原始 HTML 内容

    Returns:
        str: 过滤后的 HTML 内容
    """
    return re.sub(
        SCRIPT_TAG_PATTERN,
        "",
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )


def download_and_save_page(
    page: "Page",
    registration_number: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
    timeout_page_load: int = 10000,
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY,
) -> bool:
    """下载并保存单个页面

    Args:
        page: Playwright 页面对象
        registration_number: 注册号
        download_path: 下载保存路径
        thread_db: 数据库连接
        thread_id: 线程ID
        timeout_page_load: 页面加载超时时间（毫秒，优化点 #1）
        page_load_strategy: 页面加载等待策略（优化点 #4）

    Returns:
        bool: 是否成功
    """
    try:
        # 切换到当前标签页
        page.bring_to_front()

        # 确保页面已加载完成（使用配置的超时时间和加载策略，优化点 #1, #4）
        # 验证页面加载策略有效性
        valid_strategies = [
            PAGE_LOAD_STATE_DOMCONTENTLOADED,
            PAGE_LOAD_STATE_LOAD,
            PAGE_LOAD_STATE_NETWORKIDLE,
        ]
        if page_load_strategy not in valid_strategies:
            logger.warning(
                f"线程 {thread_id} 无效的页面加载策略: {page_load_strategy}，使用默认值: {DEFAULT_PAGE_LOAD_STRATEGY}"
            )
            page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY

        # 类型转换：确保 page_load_strategy 是 Literal 类型
        load_state: Literal["domcontentloaded", "load", "networkidle"] = (
            page_load_strategy  # type: ignore[assignment]
        )
        try:
            page.wait_for_load_state(load_state, timeout=timeout_page_load)
        except Exception as load_state_error:
            # 优化点 #6 - 异常信息详细化：详细记录异常信息，区分可忽略异常

            # 判断是否可忽略（超时异常在页面加载场景下通常可忽略，因为页面可能已经加载完成）
            if is_ignorable_exception(load_state_error):
                # 可忽略异常，记录 DEBUG 级别日志
                log_exception_details(
                    load_state_error,
                    "等待页面加载完成（可忽略）",
                    thread_id,
                    logger,
                    level="debug",
                    additional_info={
                        "注册号": registration_number,
                        "操作": "继续处理",
                        "说明": "页面可能已加载完成，继续处理",
                    },
                )
            else:
                # 需处理异常，记录 WARNING 级别日志
                log_exception_details(
                    load_state_error,
                    "等待页面加载完成",
                    thread_id,
                    logger,
                    level="warning",
                    additional_info={
                        "注册号": registration_number,
                        "操作": "继续处理",
                        "说明": "页面加载状态等待异常，但继续处理",
                    },
                )
            # 如果已加载完成或超时，继续处理
            pass

        # 获取页面源码
        content = page.content()

        # 过滤掉 script 标签
        content = filter_script_tags(content)

        # 优化点 #19 - 输入验证不足：验证文件名和路径安全性
        from common.file import (
            validate_filename,
            sanitize_filename,
            validate_path_safety,
        )

        # 验证注册号作为文件名
        valid, error = validate_filename(registration_number)
        if not valid:
            # 清理文件名
            safe_filename = sanitize_filename(registration_number)
            logger.warning(
                f"线程 {thread_id} 注册号包含不安全字符，已清理: "
                f"{registration_number} -> {safe_filename}"
            )
            registration_number = safe_filename

        filename = f"{registration_number}{FILE_EXTENSION_HTML}"
        file_path = download_path / filename

        # 验证最终文件路径安全性
        valid, error = validate_path_safety(file_path, download_path)
        if not valid:
            raise ValueError(f"文件路径不安全: {error}")

        # 保存到文件
        file_path.write_text(content, encoding="utf-8")

        # 注意：数据库更新已移至 process_trial_batch 中进行批量更新（优化点 #3, #26）
        # 这里不再立即更新，而是由调用方收集成功后批量更新

        return True

    except Exception as e:
        logger.error(format_download_error(thread_id, registration_number, e))
        return False
    finally:
        # 关闭当前标签页
        try:
            page.close()
        except Exception as close_error:
            # 优化点 #6 - 异常信息详细化：记录关闭页面时的异常
            log_exception_details(
                close_error,
                "关闭页面",
                thread_id,
                logger,
                level="warning",
                additional_info={
                    "注册号": registration_number,
                    "说明": "关闭页面时发生异常，但不影响主流程",
                },
            )


def open_pages(
    context: "BrowserContext",
    page_trials: List[Tuple[str, str]],
    base_url: str,
    timeout_page_load: int = 30000,
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY,
) -> List[Tuple[str, str, "Page"]]:
    """一次性打开所有标签页

    Args:
        context: 浏览器上下文
        page_trials: 试验数据列表，每个元素是 (registration_number, trial_id)
        base_url: 基础URL
        timeout_page_load: 页面加载超时时间（毫秒，优化点 #1）
        page_load_strategy: 页面加载等待策略（优化点 #4）

    Returns:
        list: 页面对象列表，每个元素是 (registration_number, trial_id, page)
    """
    pages = []
    # 优化点 #19 - 输入验证不足：验证 URL
    # 验证 base_url
    valid, error = validate_url(base_url)
    if not valid:
        raise ValueError(f"基础 URL 验证失败: {error}")

    # 验证页面加载策略有效性
    valid_strategies = [
        PAGE_LOAD_STATE_DOMCONTENTLOADED,
        PAGE_LOAD_STATE_LOAD,
        PAGE_LOAD_STATE_NETWORKIDLE,
    ]
    if page_load_strategy not in valid_strategies:
        logger.warning(
            f"无效的页面加载策略: {page_load_strategy}，使用默认值: {DEFAULT_PAGE_LOAD_STRATEGY}"
        )
        page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY

    for registration_number, trial_id in page_trials:
        # 安全地构建 URL（防止 URL 注入）
        success, url, url_error = build_safe_url(base_url, {URL_PARAM_PROJ: trial_id})
        if not success:
            raise ValueError(f"URL 构建失败: {url_error}")

        page = context.new_page()
        pages.append((registration_number, trial_id, page))
        # 导航到页面（不等待加载完成，让所有页面并行加载）
        # 优化点 #4 - 页面加载等待策略优化：使用配置的页面加载策略
        # 使用 domcontentloaded 作为初始加载策略，快速启动并行加载
        page.goto(url, wait_until=PAGE_LOAD_STATE_DOMCONTENTLOADED)

    # 等待所有页面加载完成（使用配置的超时时间和加载策略，优化点 #1, #4）
    # TODO: 优化点 #6 - 异常信息详细化：详细记录页面加载超时的异常信息
    # 类型转换：确保 page_load_strategy 是 Literal 类型
    load_state: Literal["domcontentloaded", "load", "networkidle"] = (
        page_load_strategy  # type: ignore[assignment]
    )
    for registration_number, trial_id, page in pages:
        try:
            page.wait_for_load_state(load_state, timeout=timeout_page_load)
        except Exception:
            pass  # 如果超时，继续处理

    return pages

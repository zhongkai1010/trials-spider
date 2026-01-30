"""download worker 页面打开、下载与保存。"""

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, List, Literal, Tuple, cast

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from common.browser import build_safe_url, validate_url
from common.file import sanitize_filename, validate_filename, validate_path_safety

from ._constants import (
    DEFAULT_PAGE_LOAD_STRATEGY,
    FILE_EXTENSION_HTML,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    SCRIPT_TAG_PATTERN,
    URL_PARAM_PROJ,
)
from ._log_fmt import format_download_error

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

    from common.database import SQLiteClient


def _filter_script_tags(content: str) -> str:
    return re.sub(SCRIPT_TAG_PATTERN, "", content, flags=re.IGNORECASE | re.DOTALL)


def download_and_save_page(
    page: "Page",
    registration_number: str,
    download_path: Path,
    thread_db: "SQLiteClient",
    thread_id: int,
    logger: logging.Logger,
    timeout_page_load: int = 10000,
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY,
) -> bool:
    """下载并保存单个页面。返回是否成功。"""
    try:
        page.bring_to_front()
        valid = [PAGE_LOAD_STATE_DOMCONTENTLOADED, PAGE_LOAD_STATE_LOAD, PAGE_LOAD_STATE_NETWORKIDLE]
        if page_load_strategy not in valid:
            page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY
        load_state: Literal["domcontentloaded", "load", "networkidle"] = cast(
            Literal["domcontentloaded", "load", "networkidle"], page_load_strategy
        )
        try:
            page.wait_for_load_state(load_state, timeout=timeout_page_load)
        except PlaywrightTimeoutError as e:
            logger.error(
                "  线程 %d 注册号 %s 等待页面加载完成超时：%s - %s",
                thread_id, registration_number, type(e).__name__, str(e),
            )
        content = _filter_script_tags(page.content())
        valid_fn, _ = validate_filename(registration_number)
        if not valid_fn:
            safe = sanitize_filename(registration_number)
            logger.warning("  线程 %d 注册号包含不安全字符，已清理: %s -> %s", thread_id, registration_number, safe)
            registration_number = safe
        filename = f"{registration_number}{FILE_EXTENSION_HTML}"
        file_path = download_path / filename
        valid_path, err = validate_path_safety(file_path, download_path)
        if not valid_path:
            raise ValueError(f"文件路径不安全: {err}")
        file_path.write_text(content, encoding="utf-8")
        return True
    except Exception as e:
        logger.error(format_download_error(thread_id, registration_number, e), exc_info=True)
        return False
    finally:
        try:
            page.close()
        except Exception as close_err:
            logger.warning(
                "  线程 %d 注册号 %s 关闭页面时发生异常：%s - %s",
                thread_id, registration_number, type(close_err).__name__, str(close_err),
            )


def open_pages(
    context: "BrowserContext",
    page_trials: List[Tuple[str, str]],
    base_url: str,
    logger: logging.Logger,
    timeout_page_load: int = 30000,
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY,
) -> List[Tuple[str, str, "Page"]]:
    """一次性打开所有标签页。page_trials: [(registration_number, trial_id)]。"""
    pages: List[Tuple[str, str, "Page"]] = []
    valid, err = validate_url(base_url)
    if not valid:
        raise ValueError(f"基础 URL 验证失败: {err}")
    valid_states = [PAGE_LOAD_STATE_DOMCONTENTLOADED, PAGE_LOAD_STATE_LOAD, PAGE_LOAD_STATE_NETWORKIDLE]
    if page_load_strategy not in valid_states:
        page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY
    for registration_number, trial_id in page_trials:
        ok, url, url_err = build_safe_url(base_url, {URL_PARAM_PROJ: trial_id})
        if not ok:
            raise ValueError(f"URL 构建失败: {url_err}")
        page = context.new_page()
        pages.append((registration_number, trial_id, page))
        page.goto(url, wait_until=PAGE_LOAD_STATE_DOMCONTENTLOADED)
    load_state: Literal["domcontentloaded", "load", "networkidle"] = cast(
        Literal["domcontentloaded", "load", "networkidle"], page_load_strategy
    )
    for _rn, _tid, page in pages:
        try:
            page.wait_for_load_state(load_state, timeout=timeout_page_load)
        except PlaywrightTimeoutError:
            pass
    return pages

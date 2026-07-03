"""ChiCTR 浏览器工具函数.

封装列表首页总页数解析、详情页保存等逻辑，供 scraper / download worker 使用。
"""

import re
import time
from configparser import ConfigParser
from pathlib import Path
from typing import Optional

from playwright.sync_api import (
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

from apps.chictr.constants import (
    PARAM_PROJ,
    PROJ_BASE_URL,
    SCRIPT_TAG_PATTERN,
    SEARCH_PROJ_BASE_URL,
)
from apps.chictr.utils.file import save_trial_detail_html
from common.browser_config import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.log import Logger

# ChiCTR 站点根 URL，用于拼接相对 href
CHICTR_BASE_URL = "https://www.chictr.org.cn"

# 分页区域 "共 N 页" 的正则, 用于提取总页数
RE_TOTAL_PAGES = re.compile(r"共\s*(\d+)\s*页")


def fetch_chictr_total_pages(
    scraper_config: BrowserConfig,
    config: ConfigParser,
    logger: Logger,
) -> int:
    """使用单独 sync_playwright 打开 ChiCTR 列表首页并解析总页数."""
    page_timeout = getattr(scraper_config, "page_timeout", 30000) or 30000
    total_pages = 1

    with sync_playwright() as playwright:
        browser = create_browser(playwright, scraper_config)
        try:
            context = create_browser_context(browser, scraper_config)
            page = create_browser_page(context)
            page.goto(SEARCH_PROJ_BASE_URL, wait_until="networkidle", timeout=page_timeout)

            try:
                # 分页信息在页底, 如 "首页 < 1 2 ... > 尾页 共 11627 页 每页10条"
                locator = page.get_by_text(RE_TOTAL_PAGES, exact=False)
                text = locator.first.inner_text()
                match = RE_TOTAL_PAGES.search(text)
                if match:
                    total_pages = max(1, int(match.group(1)))
            except Exception as e:
                logger.warning("  解析总页数失败: {}, 使用默认 1", e)
        finally:
            browser.close()

    return total_pages


def get_table_rows_from_page(
    page: Page,
    timeout_table_ms: int,
    logger: Logger,
) -> list[dict[str, Optional[str]]]:
    """从当前页表格解析数据. 列顺序: 历史版本, 注册号, 注册题目+机构, 研究类型, 注册时间."""
    timeout_ms = timeout_table_ms or 10000
    rows_data: list[dict[str, Optional[str]]] = []
    try:
        page.wait_for_selector("table tbody tr", timeout=timeout_ms)
        trs = page.query_selector_all("table tbody tr")
        for tr in trs:
            cells = tr.query_selector_all("td")
            if len(cells) < 5:
                continue
            registration_number = (cells[1].inner_text() or "").strip()
            if not registration_number:
                continue

            # 注册题目、机构、研究类型、注册时间
            title_cell = cells[2]
            title_anchor = title_cell.query_selector("a")
            institution_p = title_cell.query_selector("p")

            research_title: Optional[str]
            institution: Optional[str] = None

            if title_anchor:
                # 优先使用 a 标签的 title 属性, 否则退回文本内容
                research_title = (title_anchor.get_attribute("title") or title_anchor.inner_text() or "").strip() or None
            else:
                research_title = (title_cell.inner_text() or "").strip() or None

            if institution_p:
                institution_text = (institution_p.inner_text() or "").strip()
                if institution_text:
                    institution = institution_text

            research_type = (cells[3].inner_text() or "").strip() or None
            registration_time = (cells[4].inner_text() or "").strip() or None

            # 历史版本链接: 构造完整 URL, 并从中提取 trial_id
            history_anchor = cells[0].query_selector("a")
            history_url = None
            trial_id: Optional[str] = None
            if history_anchor:
                href = history_anchor.get_attribute("href")
                if href and href.strip():
                    raw_href = href.strip()
                    if raw_href.startswith("http://") or raw_href.startswith("https://"):
                        history_url = raw_href
                    elif raw_href.startswith("/"):
                        history_url = f"{CHICTR_BASE_URL}{raw_href}"
                    else:
                        history_url = f"{CHICTR_BASE_URL}/{raw_href}"

                    # 尝试从链接参数中提取 trial_id, 例如 ...proj=XXXX& 或 ...project=XXXX&
                    for key in ("proj=", "project="):
                        if key in raw_href:
                            try:
                                trial_id = raw_href.split(key, 1)[1].split("&", 1)[0]
                            except (IndexError, ValueError):
                                trial_id = None
                            break

            # 如果历史版本列没有提供 trial_id, 尝试从题目列的详情链接中提取
            if trial_id is None and title_anchor is not None:
                href2 = title_anchor.get_attribute("href")
                if href2 and href2.strip():
                    raw_href2 = href2.strip()
                    for key in ("proj=", "project="):
                        if key in raw_href2:
                            try:
                                trial_id = raw_href2.split(key, 1)[1].split("&", 1)[0]
                            except (IndexError, ValueError):
                                trial_id = None
                            break

            rows_data.append(
                {
                    "registration_number": registration_number,
                    "research_title": research_title,
                    "institution": institution,
                    "trial_id": trial_id,
                    "research_type": research_type,
                    "registration_time": registration_time,
                    "history_url": history_url,
                }
            )
    except Exception as e:
        logger.warning("  当前页表格解析异常: {}", e)
    return rows_data


# ---------- 详情页下载相关 ----------


def build_proj_url(trial_id: str) -> str:
    """拼接详情页 URL：proj 传入 trial_id。"""
    q = f"{PARAM_PROJ}={trial_id}"
    return f"{PROJ_BASE_URL}?{q}"


def filter_script_tags(html: str) -> str:
    """移除 HTML 中的 script 标签。"""
    return re.sub(SCRIPT_TAG_PATTERN, "", html)


_PAGE_NAVIGATING_CONTENT_MARKERS: tuple[str, ...] = (
    "page is navigating",
    "unable to retrieve content because the page is navigating",
)


def _is_page_navigating_content_error(exc: BaseException) -> bool:
    """判断是否为 Playwright 在页面导航中读取 content 时的典型错误。"""
    msg = str(exc).lower()
    return any(marker in msg for marker in _PAGE_NAVIGATING_CONTENT_MARKERS)


def wait_chictr_proj_page_ready(page: Page, timeout_ms: int) -> None:
    """goto 后等待 ChiCTR 详情页停止导航，再读取 HTML。

    处理流程：
    1. 等待 load 事件，确保主文档加载完成。
    2. 尽力等待 networkidle，长连接超时不阻断后续 content 重试。

    Args:
        page: 已打开详情页的 Playwright Page。
        timeout_ms: 各 wait_for_load_state 的超时毫秒数。
    """
    try:
        page.wait_for_load_state("load", timeout=timeout_ms)
    except PlaywrightTimeoutError:
        pass
    try:
        page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 30_000))
    except PlaywrightTimeoutError:
        pass


def wait_chictr_history_page_ready(page: Page, timeout_ms: int) -> None:
    """历史版本列表页 goto 后的等待策略，与 ``wait_chictr_proj_page_ready`` 一致。

    ChiCTR 页面可能存在长连接，networkidle 使用 capped 超时，失败不阻断后续解析。
    """
    wait_chictr_proj_page_ready(page, timeout_ms)


# 单条页面加载超过该秒数时写 INFO，便于从日志判断「进度条不动」是慢还是卡死
SLOW_PAGE_LOG_THRESHOLD_SEC = 15.0

# 每隔多少条写一次区间进度 INFO
PAGE_PROGRESS_LOG_INTERVAL = 25


def load_chictr_page_html(
    page: Page,
    url: str,
    page_timeout_ms: int,
    *,
    logger: Logger | None = None,
    log_context: str = "",
) -> tuple[str, float]:
    """打开 URL 并返回 HTML，同时返回耗时（秒）。

    Args:
        page: Playwright Page。
        url: 目标地址。
        page_timeout_ms: goto / wait 超时毫秒数。
        logger: 可选；耗时超过 ``SLOW_PAGE_LOG_THRESHOLD_SEC`` 时写 INFO。
        log_context: 慢加载日志附加上下文（如线程号、登记号）。

    Returns:
        ``(html, elapsed_sec)``。

    Raises:
        PlaywrightTimeoutError: goto 超时。
        其他 ``page.content()`` 重试后仍失败的异常。
    """
    started = time.monotonic()
    page.goto(url, wait_until="domcontentloaded", timeout=page_timeout_ms)
    wait_chictr_history_page_ready(page, page_timeout_ms)
    html = get_page_content_with_retry(page, timeout_ms=page_timeout_ms)
    elapsed = time.monotonic() - started
    if logger is not None and elapsed >= SLOW_PAGE_LOG_THRESHOLD_SEC:
        logger.info("  {}页面加载耗时 {:.1f}s", log_context, elapsed)
    return html, elapsed


def get_page_content_with_retry(
    page: Page,
    *,
    timeout_ms: int = 60_000,
    max_retries: int = 3,
) -> str:
    """读取页面 HTML，导航未完成时短间隔重试。

    Args:
        page: 当前详情页。
        timeout_ms: 每次重试前 wait_for_load_state 的超时。
        max_retries: 最大尝试次数。

    Returns:
        页面 HTML 字符串。

    Raises:
        最后一次 page.content() 抛出的异常。
    """
    last_exc: BaseException | None = None
    for attempt in range(max_retries):
        try:
            return page.content()
        except Exception as exc:
            if not _is_page_navigating_content_error(exc) or attempt >= max_retries - 1:
                raise
            last_exc = exc
            wait_chictr_proj_page_ready(page, timeout_ms)
            time.sleep(0.3 * (attempt + 1))
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("get_page_content_with_retry: 未获取到 content")


def save_page_and_mark(
    page: Page,
    row: dict[str, object],
    download_dir: Path,
    logger: Logger,
    filter_script: bool = True,
    page_timeout_ms: int = 60_000,
) -> None:
    """读取当前 tab 内容，保存到 download_dir。

    文件名格式由 utils.file.save_trial_detail_html 封装。出错或逻辑不符合时抛出异常，
    由调用方 try/except 处理、写日志与计数；页面关闭由调用方负责。

    Args:
        page: 已打开详情页的 Playwright Page。
        row: 含 registration_number、registration_time 等字段的记录。
        download_dir: HTML 保存目录。
        logger: 日志器（保留以与调用方签名一致）。
        filter_script: 是否在保存前移除 script 标签。
        page_timeout_ms: 读取 content 重试时的页面等待超时。

    Raises:
        ValueError: 文件名为空或路径不安全（来自 save_trial_detail_html）。
        OSError: 写入文件失败。
    """
    registration_number = (str(row.get("registration_number") or "")).strip()
    content = get_page_content_with_retry(page, timeout_ms=page_timeout_ms)
    if filter_script:
        content = filter_script_tags(content)
    save_trial_detail_html(
        content,
        download_dir,
        registration_number,
        row.get("registration_time"),
    )

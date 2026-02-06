"""ChiCTR 浏览器工具函数.

封装列表首页总页数解析、详情页批量开 tab 与保存等逻辑，供 scraper / download worker 使用。
"""

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from playwright.sync_api import (
    BrowserContext,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

from apps.chictr.constants import PARAM_PROJ, PROJ_BASE_URL, SCRIPT_TAG_PATTERN
from apps.chictr.utils.file import save_trial_detail_html
from apps.chictr.utils.types import ScraperConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

# ChiCTR 列表页基础 URL (页码参数: ?page=1, ?page=2, ...)
LIST_BASE_URL = "https://www.chictr.org.cn/searchproj.html"

CHICTR_BASE_URL = "https://www.chictr.org.cn"


# 分页区域 "共 N 页" 的正则, 用于提取总页数
RE_TOTAL_PAGES = re.compile(r"共\s*(\d+)\s*页")


def fetch_chictr_total_pages(
    scraper_config: ScraperConfig,
    config: ConfigParser,
    logger: logging.Logger,
) -> int:
    """使用单独 sync_playwright 打开 ChiCTR 列表首页并解析总页数."""
    page_timeout = getattr(scraper_config, "page_timeout", 30000) or 30000

    with sync_playwright() as playwright:
        browser = create_browser(playwright, scraper_config)
        try:
            context = create_browser_context(browser, scraper_config)
            page = create_browser_page(context)
            page.goto(LIST_BASE_URL, wait_until="networkidle", timeout=page_timeout)

            try:
                # 分页信息在页底, 如 "首页 < 1 2 ... > 尾页 共 11627 页 每页10条"
                locator = page.get_by_text(RE_TOTAL_PAGES, exact=False)
                text = locator.first.inner_text()
                match = RE_TOTAL_PAGES.search(text)
                if match:
                    total_pages = max(1, int(match.group(1)))
            except Exception as e:
                logger.warning("  解析总页数失败: %s, 使用默认 1", e)
        finally:
            browser.close()

    return total_pages


def get_table_rows_from_page(
    page: Page,
    timeout_table_ms: int,
    logger: logging.Logger,
) -> List[Dict[str, Optional[str]]]:
    """从当前页表格解析数据. 列顺序: 历史版本, 注册号, 注册题目+机构, 研究类型, 注册时间."""
    timeout_ms = timeout_table_ms or 10000
    rows_data: List[Dict[str, Optional[str]]] = []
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
                research_title = (
                    title_anchor.get_attribute("title") or title_anchor.inner_text() or ""
                ).strip() or None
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
        logger.warning("  当前页表格解析异常: %s", e)
    return rows_data


# ---------- 详情页下载相关 ----------


def build_proj_url(trial_id: str) -> str:
    """拼接详情页 URL：proj 传入 trial_id。"""
    q = f"{PARAM_PROJ}={trial_id}"
    return f"{PROJ_BASE_URL}?{q}"


def filter_script_tags(html: str) -> str:
    """移除 HTML 中的 script 标签。"""
    return re.sub(SCRIPT_TAG_PATTERN, "", html)


def open_batch_tabs(
    context: BrowserContext,
    rows: List[Dict[str, object]],
    page_timeout_ms: int,
    logger: logging.Logger,
) -> List[Tuple[Dict[str, object], Page]]:
    """按 batch 一次性打开所有 tab，导航到详情页，等待 networkidle。返回 [(row, page), ...]。"""
    pages_with_rows: List[Tuple[Dict[str, object], Page]] = []
    for row in rows:
        trial_id = (str(row.get("trial_id") or "")).strip()
        if not trial_id:
            continue
        url = build_proj_url(trial_id)
        page = create_browser_page(context)
        try:
            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=page_timeout_ms,
            )
        except PlaywrightTimeoutError as e:
            logger.warning("  trial_id=%s 导航超时: %s", trial_id, e)
        pages_with_rows.append((row, page))

    if not pages_with_rows:
        return pages_with_rows

    def _wait_networkidle(page: Page, timeout_ms: int) -> None:
        try:
            page.wait_for_load_state("networkidle", timeout=timeout_ms)
        except PlaywrightTimeoutError:
            pass

    with ThreadPoolExecutor(max_workers=len(pages_with_rows)) as executor:
        futures = {
            executor.submit(_wait_networkidle, page, page_timeout_ms): (_row, page)
            for _row, page in pages_with_rows
        }
        for future in as_completed(futures):
            try:
                future.result()
            except Exception:
                pass

    return pages_with_rows


def save_page_and_mark(
    page: Page,
    row: Dict[str, object],
    download_dir: Path,
    logger: logging.Logger,
    filter_script: bool = True,
) -> None:
    """读取当前 tab 内容，保存到 download_dir。

    文件名格式由 utils.file.save_trial_detail_html 封装。出错或逻辑不符合时抛出异常，
    由调用方 try/except 处理、写日志与计数。调用方不关闭 page，本函数内会关闭。

    Raises:
        ValueError: 文件名为空或路径不安全（来自 save_trial_detail_html）。
        OSError: 写入文件失败。
    """
    registration_number = (str(row.get("registration_number") or "")).strip()
    try:
        content = page.content()
        if filter_script:
            content = filter_script_tags(content)
        save_trial_detail_html(
            content,
            download_dir,
            registration_number,
            row.get("registration_time"),
        )
    finally:
        try:
            page.close()
        except Exception as close_err:
            logger.debug("  关闭 tab 登记号=%s 异常: %s", registration_number, close_err)

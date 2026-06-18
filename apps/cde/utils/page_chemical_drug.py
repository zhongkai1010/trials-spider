"""CDE 中国上市药品目录（hymlj）列表页与详情页 Playwright 操作。

逻辑对齐 ``tests/nmpa/drug/text_open_drug_list.py``、``text_open_drug_details.py``。
"""

import re
from typing import Any, Optional

from playwright.sync_api import BrowserContext, Page, sync_playwright

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.log import Logger

GET_LIST_URL_GLOB = "**/hymlj/getList*"
PAGE_TIMEOUT_MS_DEFAULT = 60000

# 与 details.html / text_open_drug_details 一致
DRUG_DETAIL_CELL_IDS: list[tuple[str, str]] = [
    ("hxcf", "活性成分"),
    ("hxcfen", "活性成分（英文）"),
    ("ypmc", "药品名称"),
    ("ypmcen", "药品名称（英文）"),
    ("spm", "商品名"),
    ("spmen", "商品名（英文）"),
    ("jx", "剂型"),
    ("gytj", "给药途径"),
    ("gg", "规格"),
    ("cbzj", "参比制剂"),
    ("jpxzl", "ATC代码"),
    ("pzwh", "批准文号/注册证号"),
    ("scpzrq", "批准日期"),
    ("ssxkzcyr", "上市许可持有人"),
    ("sccs", "生产厂商"),
    ("ssxszt", "上市销售状况"),
    ("sllb", "收录类别"),
    ("smsContent", "说明书"),
    ("spbgContent", "审评报告"),
]


def pages_total_size_from_getlist(payload: Any) -> tuple[Optional[Any], Optional[Any], Optional[Any]]:
    """从 getList JSON 中解析 ``pages`` / ``total`` / ``size``。"""
    cur: Any = payload
    for _ in range(4):
        if not isinstance(cur, dict):
            break
        if any(k in cur for k in ("pages", "total", "size")):
            return cur.get("pages"), cur.get("total"), cur.get("size")
        cur = cur.get("data")
    return None, None, None


def records_from_getlist_json(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """取出 ``records`` 列表。"""
    inner = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(inner, dict):
        return []
    rec = inner.get("records") or inner.get("list") or []
    return rec if isinstance(rec, list) else []


def fill_laypage_skip_input(page: Page, value: str, timeout_ms: int = PAGE_TIMEOUT_MS_DEFAULT) -> None:
    """填写分页跳页输入框。"""
    skip_input = page.locator(".layui-laypage-skip input.layui-input").first
    skip_input.wait_for(state="attached", timeout=timeout_ms)
    skip_input.fill(value)


def click_laypage_confirm_and_get_list(page: Page, timeout_ms: int = PAGE_TIMEOUT_MS_DEFAULT) -> dict[str, Any]:
    """点击分页「确定」并返回 getList JSON。"""
    btn_el = page.locator(".layui-laypage-skip button.layui-laypage-btn").first
    btn_el.wait_for(state="attached", timeout=timeout_ms)
    with page.expect_response(GET_LIST_URL_GLOB, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    return response_info.value.json()


def goto_list_first_getlist(
    page: Page,
    target_url: str,
    timeout_ms: int,
) -> dict[str, Any]:
    """打开列表页并等待首包 getList，返回 JSON。"""
    with page.expect_response(GET_LIST_URL_GLOB, timeout=timeout_ms) as resp_info:
        page.goto(target_url, timeout=timeout_ms)
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    return resp_info.value.json()


def fetch_list_page_json(
    page: Page,
    page_num: int,
    timeout_ms: int,
) -> dict[str, Any]:
    """拉取指定页码的 getList JSON（1 基）。当前页已是目标时可仍发一次请求。"""
    fill_laypage_skip_input(page, str(page_num), timeout_ms=timeout_ms)
    return click_laypage_confirm_and_get_list(page, timeout_ms=timeout_ms)


def get_drug_list_total_pages(
    browser_config: BrowserConfig,
    target_url: str,
    logger: Logger | None = None,
) -> int:
    """打开列表页，从首包 getList 解析总页数 ``pages``。"""
    timeout_ms = int(getattr(browser_config, "page_timeout", PAGE_TIMEOUT_MS_DEFAULT) or PAGE_TIMEOUT_MS_DEFAULT)
    if logger:
        logger.info("  获取药品目录总页数: target_url={}", target_url)
    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            page.set_default_timeout(timeout_ms)
            data = goto_list_first_getlist(page, target_url, timeout_ms)
            pages, total, size = pages_total_size_from_getlist(data)
            pages_i = int(pages or 0)
            if logger:
                logger.info("  首包 getList: pages={} total={} size={}", pages, total, size)
            context.close()
            browser.close()
            return pages_i
    except Exception as e:
        if logger:
            logger.exception(
                "  获取药品目录总页数失败: {}",
                e,
            )
        return 0


def extract_drug_detail_fields_from_html(html: str) -> dict[str, str]:
    """从已保存的详情页 HTML 中解析 ``td[id]`` 文本，键为中文标签（与 ``extract_drug_detail_fields`` 一致）。"""
    out: dict[str, str] = {}
    for elem_id, label in DRUG_DETAIL_CELL_IDS:
        pat = rf'<td[^>]*\bid\s*=\s*["\']{re.escape(elem_id)}["\'][^>]*>(.*?)</td>'
        m = re.search(pat, html, flags=re.DOTALL | re.IGNORECASE)
        if not m:
            out[label] = ""
            continue
        inner = m.group(1)
        text = re.sub(r"<script[\s\S]*?</script>", " ", inner, flags=re.IGNORECASE)
        text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        out[label] = text
    return out


def extract_drug_detail_fields(page: Page, timeout_ms: int = PAGE_TIMEOUT_MS_DEFAULT) -> dict[str, str]:
    """读取 ``table.drug-lists`` 各 ``td[id]``，返回中文标签 -> 文本。"""
    table = page.locator("table.drug-lists").first
    table.wait_for(state="attached", timeout=timeout_ms)
    out: dict[str, str] = {}
    for elem_id, label in DRUG_DETAIL_CELL_IDS:
        cell = page.locator(f"#{elem_id}").first
        cell.wait_for(state="attached", timeout=min(15000, timeout_ms))
        out[label] = cell.inner_text().strip()
    return out


def hymlj_root_url(page: Page) -> str:
    """当前页 ``…/hymlj`` 根 URL。"""
    m = re.match(r"(https?://[^/]+/hymlj)", page.url)
    if m:
        return m.group(1).rstrip("/")
    return "https://www.cde.org.cn/hymlj"


def detail_page_url(id_code: str) -> str:
    """品种详情页完整 URL。"""
    return f"https://www.cde.org.cn/hymlj/detailPage/{id_code.strip()}"


def close_pages_safely(pages: list[Page]) -> None:
    """逐个关闭 ``Page``，忽略关闭时的异常。"""
    for p in pages:
        try:
            p.close()
        except Exception:
            pass


def open_detail_batch(
    context: BrowserContext,
    chunk: list[str],
    timeout_ms: int,
    reuse_page: Optional[Page] = None,
) -> list[Page]:
    """为 ``chunk`` 中每个 ``id_code`` 准备一页：可选复用已有页作第一个 tab，其余 ``new_page``。

    导航策略：先各页 ``commit``，再依次 ``domcontentloaded``、``networkidle``。
    """
    n = len(chunk)
    if reuse_page is not None:
        pages = [reuse_page] + [context.new_page() for _ in range(max(0, n - 1))]
    else:
        pages = [context.new_page() for _ in range(n)]
    try:
        for p, idc in zip(pages, chunk):
            p.set_default_timeout(timeout_ms)
            p.goto(detail_page_url(idc), wait_until="commit", timeout=timeout_ms)
        for p in pages:
            p.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
        for p in pages:
            p.wait_for_load_state("networkidle", timeout=timeout_ms)
        return pages
    except Exception:
        close_pages_safely(pages)
        raise

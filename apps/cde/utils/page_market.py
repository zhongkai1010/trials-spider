"""CDE 上市后变更公示列表页：分页与 getPostMarketList 响应解析。

与 ``tests/cde/11_market_drug/test_open_market_list.py`` 一致：分页在 ``content_*`` 根下 ``.layui-laypage-skip``。
上市后变更单条详情页：``postmarketpage?acceptidCODE=``，表格结构见 ``tests/cde/11_market_drug/details.html``。
"""

import json
from typing import Any
from urllib.parse import quote

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser_config import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_POST_MARKET_LIST_API = "**/main/xxgk/getPostMarketList*"

#: 上市后变更公示详情页（query 为列表接口返回的 ``acceptidCODE``）
POSTMARKET_DETAIL_PAGE_BASE = "https://www.cde.org.cn/main/xxgk/postmarketpage"

#: 详情表 ``td`` 首列标签（去掉冒号）到 ``cde_market_drug`` 列名
_POSTMARKET_DETAIL_LABEL_TO_COLUMN: dict[str, str] = {
    "受理号": "accept_id",
    "药品名称": "drgnamecn",
    "药品类型": "drug_type",
    "注册分类": "registerkind",
    "承办日期": "createddate",
    "公示日期": "public_notice_date",
    "企业名称": "companys",
}


def postmarket_detail_url(acceptid_code: str) -> str:
    """拼接上市后变更详情页 URL（``acceptidCODE`` 做 query 编码）。"""
    code = (acceptid_code or "").strip()
    return f"{POSTMARKET_DETAIL_PAGE_BASE}?acceptidCODE={quote(code, safe='')}"


def _safe_inner_text(page: Page, selector: str, *, timeout_ms: int) -> str:
    loc = page.locator(selector)
    if loc.count() == 0:
        return ""
    try:
        return loc.first.inner_text(timeout=timeout_ms).strip()
    except Exception:
        return ""


def scrape_postmarket_detail_fields(
    page: Page,
    *,
    timeout_ms: int,
    logger,
) -> dict[str, Any]:
    """解析详情页 ``table.detail_table`` 与 ``#drgnamecn`` / ``#gsdate``，返回写入库用的字段字典。

    含 ``attachment``：``a.textLink[data-fileid]`` 列表的 JSON 字符串。
    """
    wait_ms = min(max(5000, timeout_ms), 120000)
    page.wait_for_selector("table.detail_table", timeout=wait_ms)
    out: dict[str, Any] = {
        "accept_id": "",
        "drgnamecn": "",
        "drug_type": "",
        "registerkind": "",
        "createddate": "",
        "public_notice_date": "",
        "companys": "",
        "attachment": "[]",
    }
    cell_timeout = min(8000, wait_ms)
    drg = _safe_inner_text(page, "#drgnamecn", timeout_ms=cell_timeout)
    gs = _safe_inner_text(page, "#gsdate", timeout_ms=cell_timeout)
    if drg:
        out["drgnamecn"] = drg
    if gs:
        out["public_notice_date"] = gs

    rows = page.locator("table.detail_table tr")
    row_count = rows.count()
    for i in range(row_count):
        row = rows.nth(i)
        tds = row.locator("td")
        n = tds.count()
        if n < 2:
            continue
        texts: list[str] = []
        for j in range(n):
            try:
                texts.append(tds.nth(j).inner_text(timeout=cell_timeout).strip())
            except Exception:
                texts.append("")
        if not texts[0]:
            continue
        if "detail_title" in (row.get_attribute("class") or ""):
            continue
        if texts[0].startswith("附件"):
            continue

        def _apply_pair(label_raw: str, value_raw: str) -> None:
            label = label_raw.rstrip(":").strip()
            col = _POSTMARKET_DETAIL_LABEL_TO_COLUMN.get(label)
            if not col:
                return
            val = (value_raw or "").strip()
            if not val:
                return
            if col == "drgnamecn" and out["drgnamecn"]:
                return
            if col == "public_notice_date" and out["public_notice_date"]:
                return
            out[col] = val

        if n >= 4 and texts[0].endswith(":") and texts[2].endswith(":"):
            _apply_pair(texts[0], texts[1])
            _apply_pair(texts[2], texts[3])
        elif n >= 2 and texts[0].endswith(":"):
            _apply_pair(texts[0], texts[1])

    links: list[dict[str, str]] = []
    anchors = page.locator("table.detail_table a.textLink[data-fileid]")
    for k in range(anchors.count()):
        a = anchors.nth(k)
        try:
            fid = (a.get_attribute("data-fileid") or "").strip()
            if not fid:
                continue
            links.append(
                {
                    "data_fileid": fid,
                    "data_acceptid": (a.get_attribute("data-acceptid") or "").strip(),
                    "data_filename": (a.get_attribute("data-filename") or "").strip(),
                }
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("  解析附件链接跳过: {}", exc)
    out["attachment"] = json.dumps(links, ensure_ascii=False)
    logger.debug("  详情解析 drgnamecn={} 公示日期={} 附件数={}", out["drgnamecn"], out["public_notice_date"], len(links))
    return out


def _parse_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getPostMarketList 顶层 JSON 解析总页数、总条数与 records。"""
    if not isinstance(data, dict):
        return 0, 0, []
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    pages = int(inner.get("pages", 0) or 0)
    total = int(inner.get("total", 0) or 0)
    raw_records = inner.get("records")
    if not isinstance(raw_records, list):
        return pages, total, []
    records = [r for r in raw_records if isinstance(r, dict)]
    return pages, total, records


def fill_market_page_input(content: Locator, value: str, *, logger) -> None:
    """在上市后变更公示列表分页区填写页码。"""
    input_el = content.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写上市后变更分页页码: {}", value)


def click_market_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getPostMarketList，返回 JSON。"""
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    logger.info("  上市后变更分页确认按钮已就绪，开始点击并等待 getPostMarketList")
    with page.expect_response(GET_POST_MARKET_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
        logger.info("  已点击上市后变更分页确认按钮，等待 getPostMarketList 响应")
    response = response_info.value
    data = response.json()
    logger.info("  getPostMarketList 完成 HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def set_market_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    *,
    timeout_ms: int,
    logger,
) -> dict[str, Any]:
    """在上市后变更列表分页区内将「条/页」下拉改为指定 value，并等待 getPostMarketList。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        getPostMarketList 响应 JSON（dict；非 dict 时返回空 dict）。
    """
    limits_select = content.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response(GET_POST_MARKET_LIST_API, timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置上市后变更每页条数 value={}", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getPostMarketList（每页条数）HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def get_market_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger,
) -> tuple[int, int]:
    """打开列表页，将每页条数设为 50 后从 getPostMarketList 响应解析总页数与总条数。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取上市后变更分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取上市后变更分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开上市后变更列表页...")
                page.goto(url, timeout=timeout_ms)
                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)
                body_dict = set_market_laypage_limits_per_page(
                    content,
                    page,
                    "50",
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info(
                    "  getPostMarketList（50 条/页）pages={} total={}",
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取上市后变更分页信息失败: {}",
            exc,
        )
        return 0, 0

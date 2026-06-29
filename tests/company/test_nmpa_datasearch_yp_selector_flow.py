"""NMPA 药品数据查询（yp）选择器流程调试脚本.

以 DOM 选择器驱动「药品生产企业」搜索与详情保存，含 intro 遮罩处理与 config HTTP 400 重试。

目标: https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp

直接运行:
    python tests/company/test_nmpa_datasearch_yp_selector_flow.py

步骤编号（调整顺序时可直接说「步骤 N」）:
    1. 打开目标页、监听 datasearch/config/*.json 并等待加载完成
    2. 关闭 intro.js 新手引导遮罩（若有）
    3. 点击「药品生产企业」入口、监听 config/*.json 并等待 HTTP 200
    4. 首页 search-input 填入关键词
    5. 点击首页 search-input 搜索按钮、监听 countNums 并等待 HTTP 200
    6. 等待所有标签页加载并切换到最后一个
    7. 关闭 intro.js 新手引导遮罩（若有）
    8. 清空结果页普通搜索输入框
    9. 遍历 COMPANY_NAMES：搜索、匹配 f0、点击详情并保存第 3 个标签页 HTML
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

# 保证直接运行时可 import common 包
_project_root = Path(__file__).resolve().parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp"
PAGE_TIMEOUT_MS = 120_000
# 新标签页内普通搜索输入框（切换到最后一个标签页后使用）
RESULT_SEARCH_INPUT_SELECTOR = "#home > div.container > div:nth-child(1) > div.search-input.myselselect > div.sousuo.putongsousuo > div > input"
# 新标签页内普通搜索按钮
RESULT_SEARCH_BUTTON_SELECTOR = "#home > div.container > div:nth-child(1) > div.search-input.myselselect > div.sousuo.putongsousuo > div > div > button"
# 点击首页搜索按钮后触发的 NMPA 统计接口
NMPA_COUNT_NUMS_API_PATTERN = "**/datasearch/data/nmpadata/countNums**"
# 点击搜索后触发的 NMPA 查询接口
NMPA_SEARCH_API_PATTERN = "**/datasearch/data/nmpadata/search?*"
# 页面初始化配置接口：config 后为随机 id，如 .../config/ff808081....json
NMPA_CONFIG_API_GLOB = "**/datasearch/config/*.json"
# 搜索结果表格（list.html 结构：序号 / 企业名称 / 许可证编号 / 统一社会信用代码 / 详情）
RESULT_TABLE_BODY_SELECTOR = ".table-box .el-table__body tbody tr.el-table__row"
DETAIL_PAGE_INDEX = 2
DOWNLOAD_DIR = Path(__file__).resolve().parent / "download"

# 待查询企业名称列表（步骤 9 遍历）
COMPANY_NAMES: list[str] = ["天晴", "辉瑞", "恒瑞", "海正", "天刀合一"]

# 点击「药品生产企业」后 config 返回 HTTP 400 时，main 重新开启浏览器的最大尝试次数
MAX_DRUG_MANUFACTURER_CLICK_RETRIES = 5


class NmpaConfigBadStatusError(RuntimeError):
    """NMPA datasearch/config 接口返回 HTTP 400 等需重启浏览器重试的错误."""


def main() -> None:
    """打开 NMPA 药品数据查询页；config 400 时重启浏览器重试，结束后按 Enter 关闭.

    处理流程：
    1. 加载浏览器配置并打印运行参数。
    2. 循环启动浏览器执行步骤 1–9；config HTTP 400 时关闭并重试。
    3. 成功或放弃后提示用户按键退出。
    """
    browser_config = load_test_browser_config()

    print(f"  目标 URL: {TARGET_URL}")
    print(f"  无头模式: {browser_config.headless}")
    print("-" * 60)

    aborted = False
    completed = False
    prompted_enter = False

    # region 浏览器重试循环
    for attempt in range(1, MAX_DRUG_MANUFACTURER_CLICK_RETRIES + 1):
        if attempt > 1:
            print("-" * 60)
            print(f"  第 {attempt}/{MAX_DRUG_MANUFACTURER_CLICK_RETRIES} 次：重新开启浏览器并重试")

        retry_after_400 = False
        wait_enter_before_close = False

        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            print("  浏览器实例已创建")
            context = create_browser_context(browser, browser_config)
            print("  浏览器上下文已创建")
            page = create_browser_page(context)
            print("  页面已初始化")

            try:
                _run_nmpa_test_flow(context, page, browser_config)
                completed = True
                wait_enter_before_close = True
            except NmpaConfigBadStatusError as exc:
                print(f"  步骤 3 失败: {exc}")
                retry_after_400 = attempt < MAX_DRUG_MANUFACTURER_CLICK_RETRIES
                if not retry_after_400:  # 已达最大重试次数
                    aborted = True
                    print(f"  已达最大重试次数 ({MAX_DRUG_MANUFACTURER_CLICK_RETRIES})，放弃重试")
            except RuntimeError as exc:
                aborted = True
                wait_enter_before_close = True
                print(f"  步骤失败: {exc}")

            if wait_enter_before_close:
                print("-" * 60)
                if aborted:
                    print("  后续步骤已跳过")
                print("  按 Enter 关闭浏览器...")
                input()
                prompted_enter = True

            context.close()
            browser.close()
            print("  浏览器已关闭")

        if completed or aborted:  # 流程已结束，不再重试
            break
        if retry_after_400:
            continue
    # endregion

    print("-" * 60)
    if aborted and not completed:
        print("  流程未完整执行")
    elif completed:
        print("  流程执行完成")

    if not prompted_enter:
        print("  按 Enter 退出...")
        input()


def log_step(step: int, desc: str) -> None:
    """打印步骤分隔线与步骤编号，便于沟通调整顺序.

    Args:
        step: 步骤编号（从 1 开始）。
        desc: 步骤说明。
    """
    print("-" * 60)
    print(f"  [步骤 {step}] {desc}")


def load_test_browser_config() -> BrowserConfig:
    """加载浏览器配置：优先含 [browser] 的 config.ini，否则使用本地默认值.

    Returns:
        非无头、超时 120s 的浏览器配置。
    """
    for candidate in (
        _project_root / "apps" / "company" / "config.ini",
        _project_root / "apps" / "cde" / "config.ini",
    ):
        if not candidate.exists():
            continue
        config = load_config(candidate)
        if not config.has_section("browser"):
            continue
        browser_config = load_browser_config(config)
        browser_config.headless = False
        browser_config.page_timeout = PAGE_TIMEOUT_MS
        print(f"  已从 {candidate} 加载浏览器配置")
        return browser_config

    print("  使用默认浏览器配置")
    return BrowserConfig(
        headless=False,
        slow_mo=100,
        page_timeout=PAGE_TIMEOUT_MS,
        viewport_width=1920,
        viewport_height=1080,
        locale="zh-CN",
        timezone="Asia/Shanghai",
    )


def wait_page_fully_loaded(page: Page) -> None:
    """等待页面 DOM、静态资源与网络请求全部加载完成.

    Args:
        page: Playwright 页面。
    """
    page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
    page.wait_for_load_state("load", timeout=PAGE_TIMEOUT_MS)
    page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
    print("  页面加载完成")


def dismiss_introjs_overlay_if_present(page: Page, *, wait_ms: int = 5000) -> None:
    """检查 intro.js 引导遮罩层，存在则点击关闭.

    Args:
        page: Playwright 页面。
        wait_ms: 等待遮罩出现的超时（毫秒）。
    """
    overlay = page.locator(".introjs-overlay")
    try:
        overlay.first.wait_for(state="visible", timeout=wait_ms)
    except PlaywrightTimeoutError:
        print("  未发现 introjs-overlay，跳过")
        return

    overlay.first.click(timeout=5000)
    print("  已点击 introjs-overlay 关闭引导层")


def _run_nmpa_test_flow(
    context: BrowserContext,
    page: Page,
    browser_config: BrowserConfig,
) -> Page:
    """按步骤 1–9 执行 NMPA 调试流程.

    处理流程：
    1. 打开首页并关闭 intro 遮罩。
    2. 点击「药品生产企业」、首页搜索并切换至结果页。
    3. 清空结果页搜索框，遍历 ``COMPANY_NAMES`` 搜索并保存详情 HTML。

    Args:
        context: Playwright 浏览器上下文。
        page: 首页标签页。
        browser_config: 浏览器配置。

    Returns:
        步骤 6 切换后的结果页 Page。

    Raises:
        NmpaConfigBadStatusError: 步骤 3 config 返回 HTTP 400。
        RuntimeError: 其他步骤失败。
    """
    log_step(1, "打开目标页、监听 config/*.json 并等待加载完成")
    _open_target_page(page, browser_config)
    print(f"  页面标题: {page.title()}")
    print(f"  当前 URL: {page.url}")

    log_step(2, "关闭 intro.js 新手引导遮罩（若有）")
    dismiss_introjs_overlay_if_present(page)

    log_step(3, "点击「药品生产企业」入口、监听 config/*.json 并等待 HTTP 200")
    _click_drug_manufacturer_link(page)

    log_step(4, "首页 search-input 填入关键词")
    _fill_company_search_input(page, keyword="恒瑞")

    log_step(5, "点击首页 search-input 搜索按钮、监听 countNums 并等待 HTTP 200")
    _click_search_input_button(page)

    log_step(6, "等待所有标签页加载并切换到最后一个")
    result_page = _wait_all_tabs_loaded_and_switch_to_last(context)
    print(f"  结果页标题: {result_page.title()}")
    print(f"  结果页 URL: {result_page.url}")

    log_step(7, "关闭 intro.js 新手引导遮罩（若有）")
    dismiss_introjs_overlay_if_present(result_page)

    log_step(8, "清空结果页普通搜索输入框")
    _clear_result_search_input(result_page)

    log_step(9, "遍历 COMPANY_NAMES：搜索、匹配 f0、点击详情并保存 HTML")
    result_page = _search_and_download_company_details(context, result_page)
    return result_page


def _search_and_download_company_details(context: BrowserContext, result_page: Page) -> Page:
    """遍历 ``COMPANY_NAMES``，搜索并保存匹配企业详情页 HTML.

    Args:
        context: Playwright 浏览器上下文。
        result_page: 搜索结果列表页。

    Returns:
        处理完毕后的列表页 Page。
    """
    search_wait_ms = 30_000
    search_input = result_page.locator(RESULT_SEARCH_INPUT_SELECTOR)
    search_button = result_page.locator(RESULT_SEARCH_BUTTON_SELECTOR)

    for company_name in COMPANY_NAMES:
        search_input.wait_for(state="visible", timeout=search_wait_ms)
        search_input.fill(company_name, timeout=search_wait_ms)
        search_button.wait_for(state="visible", timeout=search_wait_ms)

        search_data = _capture_search_response(result_page, search_button, search_wait_ms)
        if search_data is None:
            print(f"  {company_name}: 请求失败")
            continue

        records = _extract_search_list(search_data)
        if not records:
            print(f"  {company_name}: 请求成功, 无数据")
            continue

        f0 = _pick_shortest_f0(records)
        if f0 is None:
            print(f"  {company_name}: 请求成功, 无数据")
            continue

        try:
            save_path = _download_matched_detail_page(
                context, result_page, f0, wait_ms=search_wait_ms
            )
        except (PlaywrightTimeoutError, RuntimeError) as exc:
            print(f"  {company_name}: 请求成功, {f0}, 详情失败: {exc}")
            continue

        print(f"  {company_name}: 请求成功, {f0}, 已保存 {save_path.name}")

    return result_page


def _capture_search_response(
    result_page: Page,
    search_button: Any,
    search_wait_ms: int,
) -> dict[str, Any] | None:
    """点击搜索按钮并捕获 search 接口 JSON 响应.

    Args:
        result_page: 搜索结果列表页。
        search_button: 搜索按钮定位器。
        search_wait_ms: 等待超时（毫秒）。

    Returns:
        解析后的 JSON 对象；失败时返回 None。
    """
    try:
        with result_page.expect_response(NMPA_SEARCH_API_PATTERN, timeout=search_wait_ms) as response_info:
            search_button.click(timeout=search_wait_ms)
        response = response_info.value
        if response.status != 200:  # 非 200 视为请求失败
            return None
        try:
            search_data = response.json()
        except Exception:
            return None
        if not isinstance(search_data, dict):
            return None
        return search_data
    except PlaywrightTimeoutError:
        return None


def _is_nmpa_config_json_url(url: str) -> bool:
    """匹配 datasearch/config/{随机id}.json 配置接口 URL."""
    path = url.split("?", 1)[0]
    return "datasearch/config/" in path and path.endswith(".json")


def _is_nmpa_count_nums_url(url: str) -> bool:
    """匹配 datasearch/data/nmpadata/countNums 统计接口 URL."""
    return "datasearch/data/nmpadata/countNums" in url.split("?", 1)[0]


def _open_target_page(page: Page, browser_config: BrowserConfig) -> None:
    """导航到 NMPA 首页；打开页面即监听 config/*.json 并等待加载完成.

    Args:
        page: Playwright 页面。
        browser_config: 浏览器配置。
    """
    print(f"  正在打开: {TARGET_URL}")
    print(f"  已开始监听 config 接口: {NMPA_CONFIG_API_GLOB}")
    try:
        with page.expect_response(
            lambda r: _is_nmpa_config_json_url(r.url),
            timeout=browser_config.page_timeout,
        ) as response_info:
            page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        response = response_info.value
        print(f"  打开页面时已收到 config 响应, HTTP 状态: {response.status}")
        print(f"  接口 URL: {response.url}")
    except PlaywrightTimeoutError:
        print("  打开页面时未同步捕获 config 响应")
    wait_page_fully_loaded(page)


def _click_drug_manufacturer_link(page: Page, *, wait_ms: int = 30_000) -> None:
    """点击 title=药品生产企业 的 a 标签，并等待 datasearch/config/*.json 响应.

    HTTP 400 时打印日志并抛出 ``NmpaConfigBadStatusError``，供 main 重启浏览器重试。

    Args:
        page: Playwright 页面。
        wait_ms: 元素与接口等待超时（毫秒）。

    Raises:
        NmpaConfigBadStatusError: config 接口返回 HTTP 400。
        RuntimeError: 点击后未捕获 config 响应，或非 200/400 的其他状态码。
    """
    link = page.locator('a[title="药品生产企业"]')
    link.first.wait_for(state="visible", timeout=wait_ms)
    print(f"  已开始监听 config 接口: {NMPA_CONFIG_API_GLOB}")
    try:
        with page.expect_response(
            lambda r: _is_nmpa_config_json_url(r.url),
            timeout=wait_ms,
        ) as response_info:
            link.first.click(timeout=wait_ms)
        response = response_info.value
        status = response.status
        print('  已点击 a[title="药品生产企业"]')
        print(f"  已收到 config 响应, HTTP 状态: {status}")
        print(f"  接口 URL: {response.url}")
        if status == 400:  # 需重启浏览器重试
            print("  config 接口返回 HTTP 400，将关闭浏览器并重新开启后重试")
            time.sleep(10000)
            raise NmpaConfigBadStatusError(
                f"点击「药品生产企业」后 config 接口返回 HTTP 400: {response.url}"
            )
        if status != 200:
            raise RuntimeError(
                f"点击后 config 响应非 HTTP 200（实际 {status}），中止后续步骤: {response.url}"
            )
    except PlaywrightTimeoutError as exc:
        print('  已点击 a[title="药品生产企业"]')
        raise RuntimeError("点击后未同步捕获 config 响应，中止后续步骤") from exc


def _fill_company_search_input(page: Page, *, keyword: str, wait_ms: int = 30_000) -> None:
    """在 class 含 search-input 的 div 下找到 input 并输入关键词.

    Args:
        page: Playwright 页面。
        keyword: 搜索关键词。
        wait_ms: 元素等待超时（毫秒）。
    """
    search_input = page.locator('div[class*="search-input"] input').first
    search_input.wait_for(state="visible", timeout=wait_ms)
    search_input.fill(keyword, timeout=wait_ms)
    print(f"  已在 search-input 输入框填入: {keyword}")


def _click_search_input_button(page: Page, *, wait_ms: int = 30_000) -> None:
    """在 class 含 search-input 的 div 下找到 button 并点击，并等待 countNums 返回 HTTP 200.

    Args:
        page: Playwright 页面。
        wait_ms: 元素与接口等待超时（毫秒）。
    """
    search_box = page.locator('div[class*="search-input"]').first
    button = search_box.locator("button").first
    button.wait_for(state="visible", timeout=wait_ms)
    print(f"  已开始监听 countNums 接口: {NMPA_COUNT_NUMS_API_PATTERN}")
    try:
        with page.expect_response(
            lambda r: _is_nmpa_count_nums_url(r.url) and r.status == 200,
            timeout=wait_ms,
        ) as response_info:
            button.click(timeout=wait_ms)
        response = response_info.value
        print("  已点击 search-input 区域下的 button")
        print(f"  已收到 countNums 响应, HTTP 状态: {response.status}")
        print(f"  接口 URL: {response.url}")
    except PlaywrightTimeoutError:
        print("  已点击 search-input 区域下的 button")
        print("  点击后未同步捕获 countNums 响应 HTTP 200")


def _wait_all_tabs_loaded(context: BrowserContext, *, settle_ms: int = 1000) -> None:
    """等待浏览器上下文内所有标签页加载完成.

    Args:
        context: Playwright 浏览器上下文。
        settle_ms: 开始前短暂等待（毫秒）。
    """
    if not context.pages:
        return

    context.pages[0].wait_for_timeout(settle_ms)

    for idx, tab in enumerate(context.pages, start=1):
        tab.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        tab.wait_for_load_state("load", timeout=PAGE_TIMEOUT_MS)
        try:
            tab.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        except PlaywrightTimeoutError as exc:
            print(f"    标签页 {idx} networkidle 超时 (可忽略): {exc}")


def _wait_all_tabs_loaded_and_switch_to_last(context: BrowserContext, *, settle_ms: int = 1000) -> Page:
    """等待浏览器上下文内所有标签页加载完成，并切换到最后一个标签页.

    Args:
        context: Playwright 浏览器上下文。
        settle_ms: 新标签出现后的短暂等待（毫秒）。

    Returns:
        最后一个标签页 Page。

    Raises:
        RuntimeError: 浏览器上下文内无标签页。
    """
    if not context.pages:
        raise RuntimeError("浏览器上下文内无标签页")

    pages = context.pages
    print(f"  当前标签页数量: {len(pages)}")

    for idx, tab in enumerate(pages, start=1):
        print(f"  等待标签页 {idx}/{len(pages)} 加载: {tab.url}")

    _wait_all_tabs_loaded(context, settle_ms=settle_ms)

    last_page = context.pages[-1]
    last_page.bring_to_front()
    print(f"  已切换到最后一个标签页: {last_page.title()} | {last_page.url}")
    return last_page


def _sanitize_download_filename(name: str) -> str:
    """将企业名称转为可用于文件名的字符串.

    Args:
        name: 原始企业名称。

    Returns:
        去除非法字符后的文件名（不含扩展名）。
    """
    sanitized = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    return sanitized or "unknown"


def _save_page_html(page: Page, file_path: Path) -> Path:
    """保存页面 HTML 到指定路径.

    Args:
        page: 待保存的 Playwright Page。
        file_path: 目标文件路径。

    Returns:
        实际写入的文件路径。
    """
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(page.content(), encoding="utf-8")
    return file_path


def _click_detail_button_for_company(page: Page, company_name: str, *, wait_ms: int = 30_000) -> None:
    """在搜索结果表格中按企业名称定位行并点击「详情」按钮.

    Args:
        page: 搜索结果列表页。
        company_name: 与表格「企业名称」列完全一致的文本（通常为匹配到的 f0）。
        wait_ms: 元素等待超时（毫秒）。

    Raises:
        RuntimeError: 表格中未找到对应企业行。
    """
    rows = page.locator(RESULT_TABLE_BODY_SELECTOR)
    rows.first.wait_for(state="visible", timeout=wait_ms)

    for index in range(rows.count()):
        row = rows.nth(index)
        name = row.locator("td").nth(1).inner_text(timeout=wait_ms).strip()
        if name != company_name:
            continue

        row.locator('button:has-text("详情")').click(timeout=wait_ms)
        return

    raise RuntimeError(f"未在表格中找到企业: {company_name}")


def _download_matched_detail_page(
    context: BrowserContext,
    list_page: Page,
    matched_name: str,
    *,
    wait_ms: int = 30_000,
) -> Path:
    """点击匹配行详情、保存第 3 个标签页 HTML，并关闭详情页回到列表页.

    Args:
        context: Playwright 浏览器上下文。
        list_page: 当前搜索结果列表页（第 2 个标签页）。
        matched_name: 匹配到的企业名称（f0），亦用作保存文件名。
        wait_ms: 新标签页与元素等待超时（毫秒）。

    Returns:
        保存后的 HTML 文件路径。

    Raises:
        RuntimeError: 详情页未打开或标签页数量不足。
    """
    with context.expect_page(timeout=wait_ms) as page_info:
        _click_detail_button_for_company(list_page, matched_name, wait_ms=wait_ms)
    detail_page = page_info.value
    detail_page.wait_for_load_state("load", timeout=wait_ms)

    _wait_all_tabs_loaded(context)

    if len(context.pages) <= DETAIL_PAGE_INDEX:
        raise RuntimeError(f"详情页未打开，当前标签页数: {len(context.pages)}")

    detail_html_page = context.pages[DETAIL_PAGE_INDEX]
    save_path = DOWNLOAD_DIR / f"{_sanitize_download_filename(matched_name)}.html"
    _save_page_html(detail_html_page, save_path)

    context.pages[-1].close()
    list_page.bring_to_front()
    return save_path


def _fill_result_search_input(page: Page, keyword: str, *, wait_ms: int = 30_000) -> None:
    """定位新标签页普通搜索 input 并填入关键词.

    Args:
        page: 结果页 Playwright Page。
        keyword: 搜索关键词；空字符串表示清空。
        wait_ms: 元素等待超时（毫秒）。
    """
    search_input = page.locator(RESULT_SEARCH_INPUT_SELECTOR)
    search_input.wait_for(state="visible", timeout=wait_ms)
    search_input.fill(keyword, timeout=wait_ms)
    if keyword:
        print(f"  已在普通搜索 input 填入: {keyword}")
    else:
        print("  已清空普通搜索 input 文本")


def _clear_result_search_input(page: Page, *, wait_ms: int = 30_000) -> None:
    """定位新标签页普通搜索 input 并清空文本.

    Args:
        page: 结果页 Playwright Page。
        wait_ms: 元素等待超时（毫秒）。
    """
    _fill_result_search_input(page, "", wait_ms=wait_ms)


def _extract_search_list(search_data: Any) -> list[dict[str, Any]]:
    """从 NMPA search 接口响应中提取 list/records 列表.

    Args:
        search_data: NMPA search 接口 JSON 响应。

    Returns:
        搜索结果记录列表；无法解析时返回空列表。
    """
    if not isinstance(search_data, dict):
        return []

    inner = search_data.get("data")
    if not isinstance(inner, dict):
        return []

    records = inner.get("list") or inner.get("records") or inner.get("rows") or []
    if not isinstance(records, list):
        return []

    return [item for item in records if isinstance(item, dict)]


def _pick_shortest_f0_match(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """多条结果时取 f0 字段长度最短的一条.

    Args:
        records: 搜索结果记录列表。

    Returns:
        f0 最短的记录；无有效 f0 时返回 None。
    """
    candidates: list[tuple[int, dict[str, Any]]] = []
    for record in records:
        f0 = record.get("f0")
        if not isinstance(f0, str) or not f0.strip():
            continue
        candidates.append((len(f0), record))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _pick_shortest_f0(records: list[dict[str, Any]]) -> str | None:
    """多条结果时取 f0 字段长度最短的值.

    Args:
        records: 搜索结果记录列表。

    Returns:
        最短的 f0 文本；无有效 f0 时返回 None。
    """
    matched = _pick_shortest_f0_match(records)
    if matched is None:
        return None

    f0 = matched.get("f0")
    if not isinstance(f0, str) or not f0.strip():
        return None

    return f0.strip()


if __name__ == "__main__":
    print("=" * 60)
    print("  NMPA 数据查询首页 (category=yp) — company 调试脚本")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)

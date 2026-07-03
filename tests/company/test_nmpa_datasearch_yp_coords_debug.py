"""NMPA 药品数据查询（yp）坐标调试脚本.

以鼠标坐标驱动页面操作，便于探测布局与接口响应；交互较脆弱，适合本地调试。

目标: https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp

直接运行:
    python tests/company/test_nmpa_datasearch_yp_coords_debug.py

步骤:
    1. 打开首页，监听 config/*.json 并等待加载完成
    2. 点击屏幕偏下空白处关闭浮层
    3. 点击坐标切换药品生产企业，监听 config/*.json
    4. 点击搜索输入区域（782, 358）并键盘输入「公司」
    5. 点击搜索按钮区域 (1297, 364)，监听 countNums 并等待 HTTP 200
    6. 切换至最后一个标签页（不关闭其他标签）
    7. 点击屏幕偏下空白处关闭浮层（结果页）
    8–11. 循环关键词：清空 → 输入 → 搜索 → 匹配 f0、点详情、保存 download/{关键词}-{企业名}.html 后回到列表页
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent
_tests_company_dir = Path(__file__).resolve().parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser_config import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402


def main() -> None:
    """按步骤执行 NMPA 调试流程，按 Enter 后关闭浏览器.

    处理流程：
    1. 加载浏览器配置并启动 Playwright。
    2. 顺序执行步骤 1–7 进入结果页。
    3. 循环关键词执行步骤 8–11 搜索并保存详情 HTML。
    """
    browser_config = _load_test_browser_config()
    wait_ms = browser_config.page_timeout

    print("=" * 60)
    print("  NMPA yp 坐标调试")
    print("=" * 60)
    print(f"  无头模式: {browser_config.headless}")
    print("  目标: https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp")

    # region 启动浏览器并执行步骤 1–11
    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        context = create_browser_context(browser, browser_config)
        page = create_browser_page(context)
        print("  浏览器已启动")

        _log_step(1, "打开首页，监听 config/*.json 并等待加载完成")
        _step1_open_target_page(page, wait_ms=wait_ms)

        _log_step(2, "点击屏幕偏下空白处关闭浮层")
        _step2_dismiss_overlay(page)

        _log_step(3, "点击坐标切换药品生产企业，监听 config/*.json")
        _step3_switch_drug_manufacturer(page, wait_ms=wait_ms)

        _log_step(4, "点击搜索输入区域 (782, 358) 并输入「公司」")
        _step4_fill_home_search_keyword(page, wait_ms=wait_ms)

        _log_step(5, "点击搜索按钮 (1297, 364)、监听 countNums 并等待 HTTP 200")
        _step5_click_home_search_button(page, wait_ms=wait_ms)

        _log_step(6, "切换至最后一个标签页")
        page = _step6_switch_to_last_tab(context, wait_ms=wait_ms)

        _log_step(7, "点击屏幕偏下空白处关闭浮层（结果页）")
        _step7_dismiss_overlay_on_result_page(page)

        search_keywords = [
            "天晴",
            "天刀合一",
            "北京医科大学药学院生源药物化学中德联合实验室",
            "恒瑞",
            "不适用(药品临床试验申请,尚未确定本品生产)",
        ]
        for idx, keyword in enumerate(search_keywords, start=1):
            print(f"  >>> 关键词 {idx}/{len(search_keywords)}: {keyword}")

            _log_step(8, "清空结果页搜索框")
            _step8_clear_result_search_input(page, wait_ms=wait_ms)

            _log_step(9, f"键盘输入「{keyword}」")
            _step9_fill_result_search_keyword(page, wait_ms=wait_ms, keyword=keyword)

            _log_step(10, "点击搜索并打印 search 响应")
            search_data = _step10_click_result_search_button(page, wait_ms=wait_ms)

            _log_step(11, "匹配 f0、点击详情、保存 HTML 并回到列表页")
            page = _step11_process_search_result(context, page, keyword, search_data, wait_ms=wait_ms)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")
    # endregion


def _load_test_browser_config() -> BrowserConfig:
    """加载浏览器配置：优先 ``apps/company/config.ini`` 的 [browser] 节.

    Returns:
        非无头、超时 120s 的浏览器配置。
    """
    page_timeout_ms = 120_000
    config_path = _project_root / "apps" / "company" / "config.ini"
    if config_path.exists():
        config = load_config(config_path)
        if config.has_section("browser"):
            browser_config = load_browser_config(config)
            browser_config.headless = False
            browser_config.page_timeout = page_timeout_ms
            print(f"  已从 {config_path} 加载浏览器配置")
            return browser_config

    print("  使用默认浏览器配置")
    return BrowserConfig(
        headless=False,
        slow_mo=100,
        page_timeout=page_timeout_ms,
        viewport_width=1920,
        viewport_height=1080,
        locale="zh-CN",
        timezone="Asia/Shanghai",
    )


def _log_step(step: int, desc: str) -> None:
    """打印步骤分隔线与步骤编号.

    Args:
        step: 步骤编号（从 1 开始）。
        desc: 步骤说明。
    """
    print("-" * 60)
    print(f"  [步骤 {step}] {desc}")


def _is_nmpa_config_json_url(url: str) -> bool:
    """匹配 datasearch/config/{随机id}.json 配置接口 URL."""
    path = url.split("?", 1)[0]
    return "datasearch/config/" in path and path.endswith(".json")


def _is_nmpa_count_nums_url(url: str) -> bool:
    """匹配 datasearch/data/nmpadata/countNums 统计接口 URL."""
    return "datasearch/data/nmpadata/countNums" in url.split("?", 1)[0]


def _wait_page_fully_loaded(page: Page, *, timeout_ms: int) -> None:
    """等待 DOM、静态资源与网络空闲（含异步 XHR/fetch）后再继续.

    Args:
        page: Playwright 页面。
        timeout_ms: 超时（毫秒）。
    """
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    page.wait_for_load_state("load", timeout=timeout_ms)
    try:
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except PlaywrightTimeoutError as exc:
        print(f"  networkidle 超时 (站点可能有长连接，继续): {exc}")


def _run_action_expect_config(
    page: Page,
    action: Callable[[], None],
    *,
    wait_ms: int,
    action_label: str,
) -> None:
    """执行页面操作并尝试同步捕获 config 接口响应.

    Args:
        page: Playwright 页面。
        action: 触发 config 请求的操作（如 goto、click）。
        wait_ms: 等待响应超时（毫秒）。
        action_label: 日志中的操作描述。
    """
    print("  已开始监听 config 接口: **/datasearch/config/*.json")
    try:
        with page.expect_response(
            lambda r: _is_nmpa_config_json_url(r.url),
            timeout=wait_ms,
        ) as response_info:
            action()
        response = response_info.value
        print(f"  {action_label} 已收到 config 响应, HTTP 状态: {response.status}")
        print(f"  接口 URL: {response.url}")
    except PlaywrightTimeoutError:
        print(f"  {action_label} 未同步捕获 config 响应")


def _step1_open_target_page(page: Page, *, wait_ms: int) -> None:
    """步骤 1：打开 NMPA 首页并等待加载完成."""
    target_url = "https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp"
    print(f"  正在打开: {target_url}")

    def _goto() -> None:
        page.goto(target_url, timeout=wait_ms)

    _run_action_expect_config(page, _goto, wait_ms=wait_ms, action_label="打开页面")
    _wait_page_fully_loaded(page, timeout_ms=wait_ms)
    print(f"  页面加载完成: {page.title()} | {page.url}")


def _click_screen_lower_blank(page: Page) -> None:
    """点击屏幕偏下空白处关闭浮层（调试可改 dismiss_x / dismiss_y）."""
    viewport_size = page.viewport_size
    if viewport_size:
        print(f"  屏幕大小: {viewport_size['width']} x {viewport_size['height']}")
        dismiss_x = viewport_size["width"] // 2
        dismiss_y = int(viewport_size["height"] * 0.75)
    else:
        dismiss_x, dismiss_y = 960, 810
    page.mouse.click(dismiss_x, dismiss_y)
    print(f"  已点击关闭浮层 ({dismiss_x}, {dismiss_y})")
    time.sleep(2)


def _step2_dismiss_overlay(page: Page) -> None:
    """步骤 2：点击屏幕偏下空白处关闭浮层."""
    _click_screen_lower_blank(page)


def _step7_dismiss_overlay_on_result_page(page: Page) -> None:
    """步骤 7：结果页点击屏幕偏下空白处关闭浮层."""
    _click_screen_lower_blank(page)


def _step8_clear_result_search_input(page: Page, *, wait_ms: int) -> None:
    """步骤 8：点击搜索框，Right 移至末尾后 Backspace 清空（调试可改 click_x / click_y）."""
    click_x, click_y = 937, 166
    page.mouse.move(click_x, click_y)
    page.mouse.click(click_x, click_y)
    print(f"  已点击搜索输入区域 ({click_x}, {click_y})")

    text_info: dict[str, int | str] = page.evaluate(
        """([px, py]) => {
            const focused = document.activeElement;
            if (focused && (focused.tagName === 'INPUT' || focused.tagName === 'TEXTAREA')) {
                const text = focused.value || '';
                return { count: text.length, text };
            }
            const el = document.elementFromPoint(px, py);
            if (!el) return { count: 0, text: '' };
            const input = el.matches('input,textarea') ? el : el.closest('input,textarea');
            if (input) {
                const text = input.value || '';
                return { count: text.length, text };
            }
            const text = (el.innerText || el.textContent || '').trim();
            return { count: text.length, text };
        }""",
        [click_x, click_y],
    )
    count_raw = text_info.get("count") or 0
    char_count = count_raw if isinstance(count_raw, int) else 0  # evaluate 返回值需收窄为 int
    text_raw = text_info.get("text")
    current_text = text_raw if isinstance(text_raw, str) else ""
    print(f"  当前文本: {current_text!r}，共 {char_count} 个字符")

    if char_count:
        for _ in range(char_count):
            page.keyboard.press("ArrowRight")
        print(f"  已按 Right {char_count} 次，光标移至末尾")
        for _ in range(char_count):
            page.keyboard.press("Backspace")
        print(f"  已按 Backspace {char_count} 次")
    else:
        print("  无需清空（当前无文本）")


def _step9_fill_result_search_keyword(
    page: Page,
    *,
    wait_ms: int,
    keyword: str = "天晴",
) -> None:
    """步骤 9：点击搜索框后键盘输入关键词（调试可改 click_x / click_y / keyword）."""
    click_x, click_y = 937, 166
    page.mouse.move(click_x, click_y)
    page.mouse.click(click_x, click_y)
    print(f"  已点击搜索输入区域 ({click_x}, {click_y})")
    page.keyboard.type(keyword, delay=100)
    print(f"  已键盘输入搜索关键词: {keyword}")


def _extract_search_list(search_data: dict[str, Any]) -> list[dict[str, Any]]:
    """从 search 接口 JSON 中提取 data.list.

    Args:
        search_data: search 接口 JSON 响应。

    Returns:
        搜索结果记录列表；无法解析时返回空列表。
    """
    inner = search_data.get("data")
    if not isinstance(inner, dict):
        return []
    records = inner.get("list") or inner.get("records") or inner.get("rows") or []
    if not isinstance(records, list):
        return []
    return [item for item in records if isinstance(item, dict)]


def _parse_search_total(search_data: dict[str, Any]) -> int:
    """从 search 接口 JSON 中解析 data.total.

    Args:
        search_data: search 接口 JSON 响应。

    Returns:
        总条数；无法解析时返回 0。
    """
    inner = search_data.get("data")
    if not isinstance(inner, dict):
        return 0
    total = inner.get("total")
    if isinstance(total, int):
        return total
    if isinstance(total, str) and total.isdigit():
        return int(total)
    return 0


def _pick_shortest_f0_match(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """多条结果时取 f0 字段长度最短的一条记录.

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
        candidates.append((len(f0.strip()), record))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _sanitize_filename_part(name: str) -> str:
    """将关键词或企业名转为安全文件名片段.

    Args:
        name: 原始文本。

    Returns:
        去除非法字符后的文件名片段。
    """
    sanitized = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    return sanitized or "unknown"


def _save_detail_tab_and_return_list_tab(
    context: BrowserContext,
    keyword: str,
    matched_f0: str,
    *,
    wait_ms: int,
    settle_ms: int = 1000,
) -> Page:
    """等待详情标签加载，保存 HTML 后关闭最后标签并回到第 2 个标签.

    处理流程：
    1. 等待所有标签页加载并打印信息。
    2. 保存详情页 HTML 到 download 目录。
    3. 关闭详情标签并切回列表页。

    Args:
        context: Playwright 浏览器上下文。
        keyword: 搜索关键词。
        matched_f0: 匹配到的企业名称（f0）。
        wait_ms: 页面加载超时（毫秒）。
        settle_ms: 新标签打开后的短暂等待（毫秒）。

    Returns:
        第 2 个标签页（搜索结果列表页）。
    """
    if len(context.pages) < 2:
        raise RuntimeError("标签页数量不足，无法回到列表页")

    if len(context.pages) > 1:
        context.pages[0].wait_for_timeout(settle_ms)

    print(f"  当前标签页数量: {len(context.pages)}")
    for idx, tab in enumerate(context.pages, start=1):
        tab.wait_for_load_state("load", timeout=wait_ms)
        print(f"  标签页 {idx}: {tab.title()} | {tab.url}")

    detail_page = context.pages[-1]
    detail_page.bring_to_front()
    _wait_page_fully_loaded(detail_page, timeout_ms=wait_ms)

    download_dir = _tests_company_dir / "download"
    file_name = f"{_sanitize_filename_part(keyword)}-{_sanitize_filename_part(matched_f0)}.html"
    save_path = download_dir / file_name
    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_text(detail_page.content(), encoding="utf-8")
    print(f"  已保存详情页: {save_path}")

    detail_page.close()

    list_page = context.pages[1]
    list_page.bring_to_front()
    print(f"  已关闭详情标签，回到第 2 个标签: {list_page.title()} | {list_page.url}")
    return list_page


def _step10_click_result_search_button(page: Page, *, wait_ms: int) -> dict[str, Any] | None:
    """步骤 10：点击搜索按钮，监听 search 接口并返回 JSON（调试可改 click_x / click_y）."""
    click_x, click_y = 1208, 168
    search_api_pattern = "**/datasearch/data/nmpadata/search?*"

    def _click() -> None:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)

    print(f"  已开始监听 search 接口: {search_api_pattern}")
    try:
        with page.expect_response(search_api_pattern, timeout=wait_ms) as response_info:
            _click()
        response = response_info.value
        print(f"  已点击搜索按钮 ({click_x}, {click_y}), HTTP 状态: {response.status}")
        print(f"  接口 URL: {response.url}")
        try:
            search_data = response.json()
            if not isinstance(search_data, dict):
                print("  响应非对象 JSON，无法处理")
                return None
            print("  响应 JSON:")
            print(json.dumps(search_data, ensure_ascii=False, indent=2))
            return search_data
        except Exception as exc:
            print(f"  响应非 JSON 或解析失败: {exc}")
            return None
    except PlaywrightTimeoutError:
        print(f"  已点击搜索按钮 ({click_x}, {click_y})，未同步捕获 search 响应")
        return None


def _step11_process_search_result(
    context: BrowserContext,
    page: Page,
    keyword: str,
    search_data: dict[str, Any] | None,
    *,
    wait_ms: int,
) -> Page:
    """步骤 11：total>0 时匹配 f0、点击详情、保存 HTML 并回到列表页.

    Args:
        context: Playwright 浏览器上下文。
        page: 当前搜索结果列表页。
        keyword: 搜索关键词。
        search_data: 步骤 10 捕获的 search JSON。
        wait_ms: 页面加载超时（毫秒）。

    Returns:
        处理后的列表页 Page。
    """
    if search_data is None:
        print(f"  [{keyword}] 无 search 数据，跳过处理")
        return page

    code = search_data.get("code")
    total = _parse_search_total(search_data)
    print(f"  [{keyword}] code={code}, total={total}")

    if total <= 0:
        print(f"  [{keyword}] total<=0，无需处理")
        return page

    records = _extract_search_list(search_data)
    print(f"  [{keyword}] list 共 {len(records)} 条")

    matched = _pick_shortest_f0_match(records)
    if matched is None:
        print(f"  [{keyword}] list 无有效 f0，无匹配结果")
        return page

    f0_raw = matched.get("f0")
    f0 = f0_raw.strip() if isinstance(f0_raw, str) else ""
    print(f"  [{keyword}] 匹配结果（f0 最短, 长度 {len(f0)}）:")
    print(json.dumps(matched, ensure_ascii=False, indent=2))

    click_x, click_y = 1508, 336
    page.mouse.move(click_x, click_y)
    page.mouse.click(click_x, click_y)
    print(f"  [{keyword}] total>0，已点击详情区域 ({click_x}, {click_y})")

    return _save_detail_tab_and_return_list_tab(context, keyword, f0, wait_ms=wait_ms)


def _step3_switch_drug_manufacturer(page: Page, *, wait_ms: int) -> None:
    """步骤 3：点击坐标切换药品生产企业（调试可改 click_x / click_y）."""
    click_x, click_y = 862, 509

    def _click() -> None:
        page.mouse.click(click_x, click_y)

    _run_action_expect_config(page, _click, wait_ms=wait_ms, action_label=f"点击 ({click_x}, {click_y})")


def _step4_fill_home_search_keyword(page: Page, *, wait_ms: int, keyword: str = "公司") -> None:
    """步骤 4：点击搜索输入区域后键盘输入关键词（调试可改坐标与 keyword）."""
    click_x, click_y = 782, 358
    page.mouse.move(click_x, click_y)
    page.mouse.click(click_x, click_y)
    print(f"  已点击搜索输入区域 ({click_x}, {click_y})")
    page.keyboard.type(keyword, delay=100)
    print(f"  已输入: {keyword}")


def _step5_click_home_search_button(page: Page, *, wait_ms: int) -> None:
    """步骤 5：鼠标点击搜索按钮区域，监听 countNums HTTP 200（调试可改 click_x / click_y）."""
    click_x, click_y = 1297, 364

    def _click() -> None:
        page.mouse.move(click_x, click_y)
        page.mouse.click(click_x, click_y)

    print("  已开始监听 countNums 接口: **/datasearch/data/nmpadata/countNums**")
    try:
        with page.expect_response(
            lambda r: _is_nmpa_count_nums_url(r.url) and r.status == 200,
            timeout=wait_ms,
        ) as response_info:
            _click()
        response = response_info.value
        print(f"  已点击搜索按钮区域 ({click_x}, {click_y})")
        print(f"  已收到 countNums 响应, HTTP 状态: {response.status}")
        print(f"  接口 URL: {response.url}")
    except PlaywrightTimeoutError:
        print(f"  已点击搜索按钮区域 ({click_x}, {click_y})，未同步捕获 countNums 响应 HTTP 200")


def _step6_switch_to_last_tab(
    context: BrowserContext,
    *,
    wait_ms: int,
    settle_ms: int = 1000,
) -> Page:
    """步骤 6：切换到最后一个标签页（不关闭其他标签）.

    Args:
        context: Playwright 浏览器上下文。
        wait_ms: 页面加载超时（毫秒）。
        settle_ms: 新标签出现后的短暂等待（毫秒）。

    Returns:
        切换后的结果列表页。
    """
    if not context.pages:
        raise RuntimeError("浏览器上下文内无标签页")

    if len(context.pages) > 1:
        context.pages[0].wait_for_timeout(settle_ms)

    print(f"  当前标签页数量: {len(context.pages)}")
    for idx, tab in enumerate(context.pages, start=1):
        tab.wait_for_load_state("load", timeout=wait_ms)
        print(f"  标签页 {idx}: {tab.title()} | {tab.url}")

    active_page = context.pages[-1]
    active_page.bring_to_front()
    print(f"  已切换至最后一个标签页: {active_page.title()} | {active_page.url}")

    _wait_page_fully_loaded(active_page, timeout_ms=wait_ms)
    return active_page


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)

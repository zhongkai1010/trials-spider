"""浏览器操作工具模块（异步）

基于 common.browser 的异步版本，使用 Playwright async_api。
仅保留 create_browser、create_context_and_goto；CDP/init 脚本与请求头复用 common.browser 常量。
"""

from typing import TYPE_CHECKING, Any, Dict, Tuple

from playwright.async_api import BrowserContext, Page, Playwright, Response
from playwright_stealth import Stealth

from common.browser import (
    ANTIDETECT_CDP_SCRIPT,
    ANTIDETECT_INIT_SCRIPT,
    DEFAULT_PAGE_HEADERS,
    BrowserConfig,
)

if TYPE_CHECKING:
    from playwright.async_api import Browser


async def create_browser(playwright: Playwright, browser_config: BrowserConfig) -> "Browser":
    """创建浏览器实例（异步）。与参考文件 create_browser_async 一致。"""
    return await playwright.chromium.launch(
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )


async def create_browser_context(
    browser: "Browser",
    browser_config: BrowserConfig,
) -> BrowserContext:
    """创建浏览器上下文（异步）。与参考文件 create_browser_context_async 一致，使用精简 CDP 避免空白页。"""
    context_options: Dict[str, Any] = {
        "viewport": {"width": browser_config.viewport_width, "height": browser_config.viewport_height},
        "user_agent": browser_config.user_agent,
        "locale": browser_config.locale,
        "timezone_id": browser_config.timezone,
        "permissions": browser_config.permissions,
        "java_script_enabled": True,
        "accept_downloads": True,
    }
    geo = browser_config.geolocation
    if isinstance(geo, dict):
        lat, lon = geo.get("latitude"), geo.get("longitude")
        if lat is not None and lon is not None:
            try:
                opts: Dict[str, Any] = {"latitude": float(lat), "longitude": float(lon)}
                acc = geo.get("accuracy")
                if acc is not None:
                    opts["accuracy"] = float(acc)
                context_options["geolocation"] = opts
            except (TypeError, ValueError):
                pass

    context = await browser.new_context(**context_options)

    # CDP 注入（与 common.browser 一致）
    try:
        temp_page = await context.new_page()
        cdp_session = getattr(temp_page.context, "_cdp_session", None)
        if cdp_session:
            cdp_session.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": ANTIDETECT_CDP_SCRIPT},
            )
        await temp_page.close()
    except Exception:
        pass

    await context.add_init_script(ANTIDETECT_INIT_SCRIPT)
    return context


_stealth_async = Stealth()


async def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面（异步）。导航前应用 stealth, 再使用 common.browser.DEFAULT_PAGE_HEADERS。"""
    page = await context.new_page()
    await _stealth_async.apply_stealth_async(page)
    await page.set_extra_http_headers(DEFAULT_PAGE_HEADERS)
    return page


async def create_context_and_goto(
    browser: Any,
    browser_config: BrowserConfig,
    url: str,
) -> Tuple[BrowserContext, Page, Response | None]:
    """从已有浏览器创建 Context 与 Page，打开 URL（异步）。返回 (context, page)。
    与参考文件一致：先 new_page 再 goto，使用 load 等待避免空白页。
    """
    context = await create_browser_context(browser, browser_config)
    page = await create_browser_page(context)
    page_timeout = browser_config.page_timeout
    result = await page.goto(url, wait_until="networkidle", timeout=page_timeout)
    return context, page, result


__all__ = [
    "create_browser",
    "create_context_and_goto",
]

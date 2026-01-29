"""浏览器操作工具模块（异步）

基于 common.browser 的异步版本，使用 Playwright async_api。
仅保留 create_browser、create_context_and_goto，参考 async_browser 还原以避免空白页。
"""

from typing import Any, Dict, Tuple, TYPE_CHECKING

from playwright.async_api import BrowserContext, Page, Playwright

from common.browser import BrowserConfig

if TYPE_CHECKING:
    from playwright.async_api import Browser

# 与参考文件 async_browser 中 create_browser_context 的 CDP 注入一致（精简，避免空白页）
_CDP_SCRIPT = """
(function() {
    Object.defineProperty(navigator, 'webdriver', {
        get: () => false, configurable: true, enumerable: false
    });
    try {
        delete navigator.__proto__.webdriver;
        delete navigator.webdriver;
    } catch(e) {}
    Object.defineProperty(document, '$cdc_', { get: () => undefined, configurable: true });
    Object.defineProperty(document, '$chrome_asyncScriptInfo', { get: () => undefined, configurable: true });
})();
"""

# 与参考文件一致的 init 脚本
_ANTIDETECT_INIT_SCRIPT = """
// ============ WebDriver 反检测脚本 ============
const webdriverDesc = Object.getOwnPropertyDescriptor(navigator, 'webdriver');
if (!webdriverDesc || webdriverDesc.get) {
    Object.defineProperty(navigator, 'webdriver', {
        get: () => false,
        configurable: true,
        enumerable: false
    });
}
try {
    delete navigator.__proto__.webdriver;
    delete navigator.webdriver;
    if (window.navigator) {
        delete window.navigator.webdriver;
    }
} catch (e) {}

Object.defineProperty(Object.prototype, '__webdriver', {
    get: () => false,
    configurable: true,
    enumerable: false
});

try {
    Object.keys(window).forEach(key => {
        if (key.toLowerCase().includes('selenium') ||
            key.toLowerCase().includes('webdriver') ||
            key.toLowerCase().includes('driver')) {
            try { delete window[key]; } catch (e) {}
        }
    });
} catch (e) {}

window.chrome = {
    runtime: {},
    loadTimes: function() {
        return {
            commitLoadTime: Date.now() / 1000,
            connectionInfo: 'http/1.1',
            finishDocumentLoadTime: Date.now() / 1000,
            finishLoadTime: Date.now() / 1000,
            firstPaintAfterLoadTime: 0,
            firstPaintTime: Date.now() / 1000,
            navigationType: 'Other',
            npnNegotiatedProtocol: 'unknown',
            requestTime: Date.now() / 1000,
            startLoadTime: Date.now() / 1000,
            wasAlternateProtocolAvailable: false,
            wasFetchedViaSpdy: false,
            wasNpnNegotiated: false
        };
    },
    csi: function() {
        return { startE: Date.now(), onloadT: Date.now(), pageT: Date.now(), tran: 15 };
    },
    app: { isInstalled: false }
};

const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => {
    if (parameters.name === 'notifications') {
        if (typeof window.Notification !== 'undefined') {
            return Promise.resolve({ state: window.Notification.permission || 'default' });
        }
        return Promise.resolve({ state: 'default' });
    }
    return originalQuery(parameters);
};

Object.defineProperty(navigator, 'languages', {
    get: () => ['zh-CN', 'zh', 'en', 'en-US'],
    configurable: true
});

Object.defineProperty(document, '$cdc_', { get: () => undefined, configurable: true });
Object.defineProperty(document, '$chrome_asyncScriptInfo', { get: () => undefined, configurable: true });
if (window.navigator.driver) {
    delete window.navigator.driver;
}
Object.defineProperty(navigator, 'webdriver', {
    get: () => false,
    configurable: true,
    enumerable: false,
    writable: false
});
"""

# 与参考文件 create_browser_page_async 一致的请求头
_DEFAULT_PAGE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
}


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

    # 与参考文件一致的 CDP 注入（精简脚本）
    try:
        temp_page = await context.new_page()
        cdp_session = getattr(temp_page.context, "_cdp_session", None)
        if cdp_session:
            cdp_session.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": _CDP_SCRIPT},
            )
        await temp_page.close()
    except Exception:
        pass

    await context.add_init_script(_ANTIDETECT_INIT_SCRIPT)
    return context


async def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面（异步）。与参考文件 create_browser_page_async 一致的请求头。"""
    page = await context.new_page()
    await page.set_extra_http_headers(_DEFAULT_PAGE_HEADERS)
    return page


async def create_context_and_goto(
    browser: Any,
    browser_config: BrowserConfig,
    url: str,
) -> Tuple[BrowserContext, Page]:
    """从已有浏览器创建 Context 与 Page，打开 URL（异步）。返回 (context, page)。
    与参考文件一致：先 new_page 再 goto，使用 load 等待避免空白页。
    """
    context = await create_browser_context(browser, browser_config)
    page = await create_browser_page(context)
    page_timeout = browser_config.page_timeout
    await page.goto(url, wait_until="load", timeout=page_timeout)
    return context, page


__all__ = [
    "create_browser",
    "create_context_and_goto",
]

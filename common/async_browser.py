"""浏览器操作工具模块（异步）

基于 common.browser 的异步版本，使用 Playwright async_api。提供浏览器和页面的创建、
管理，以及 URL/页码验证、资源管理、错误处理等。纯辅助函数（无 I/O）从 common.browser 复用。
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from playwright.async_api import BrowserContext, Page, Playwright

from common.browser import (
    build_safe_url,
    clean_text,
    is_browser_connection_error,
    is_browser_error,
    validate_page_number,
    validate_url,
)

if TYPE_CHECKING:
    from playwright.async_api import Browser


# 与 common.browser 中 create_browser_context 的 add_init_script 一致
_ANTIDETECT_INIT_SCRIPT = """
// ============ WebDriver 反检测脚本 ============
// 注意：这个脚本在 CDP 注入之后执行，作为双重保护

// 1. 移除 webdriver 标识（关键：必须设置为 false，不能是 undefined）
const webdriverDesc = Object.getOwnPropertyDescriptor(navigator, 'webdriver');
if (!webdriverDesc || webdriverDesc.get) {
    Object.defineProperty(navigator, 'webdriver', {
        get: () => false,
        configurable: true,
        enumerable: false
    });
}

// 2. 删除 webdriver 属性（多种方式）
try {
    delete navigator.__proto__.webdriver;
    delete navigator.webdriver;
    if (window.navigator) {
        delete window.navigator.webdriver;
    }
} catch (e) {}

// 3. 防止通过 Object.prototype 检测
Object.defineProperty(Object.prototype, '__webdriver', {
    get: () => false,
    configurable: true,
    enumerable: false
});

// 4. 修改 window.navigator.webdriver（如果存在）
if (window.navigator.webdriver !== undefined) {
    delete window.navigator.webdriver;
}

// 5. 删除 __webdriver_evaluate, __selenium_unwrapped, __webdriver_script_fn 等特征
Object.keys(window).forEach(key => {
    if (key.toLowerCase().includes('selenium') ||
        key.toLowerCase().includes('webdriver') ||
        key.toLowerCase().includes('driver')) {
        try {
            delete window[key];
        } catch (e) {}
    }
});

// 6. 修改 Chrome 对象（添加完整的 chrome 对象）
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
        return {
            startE: Date.now(),
            onloadT: Date.now(),
            pageT: Date.now(),
            tran: 15
        };
    },
    app: { isInstalled: false }
};

// 7. 修改 permissions（处理 Notification）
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

// 9. 修改 navigator.languages
Object.defineProperty(navigator, 'languages', {
    get: () => ['zh-CN', 'zh', 'en', 'en-US'],
    configurable: true
});

// 10. 防止通过 document.$cdc_ 或 document.$chrome_asyncScriptInfo 检测
Object.defineProperty(document, '$cdc_', { get: () => undefined, configurable: true });
Object.defineProperty(document, '$chrome_asyncScriptInfo', { get: () => undefined, configurable: true });

// 11. 防止通过 window.navigator.driver 检测
if (window.navigator.driver) {
    delete window.navigator.driver;
}

// 12. 再次确认 webdriver 为 false
Object.defineProperty(navigator, 'webdriver', {
    get: () => false,
    configurable: true,
    enumerable: false,
    writable: false
});

// 13. 重写 Object.getOwnPropertyDescriptor 来隐藏 webdriver 的描述符
const originalGetOwnPropertyDescriptor = Object.getOwnPropertyDescriptor;
Object.getOwnPropertyDescriptor = function(obj, prop) {
    if (obj === navigator && (prop === 'webdriver' || prop === 'WebDriver')) {
        return { value: false, writable: false, enumerable: false, configurable: true };
    }
    return originalGetOwnPropertyDescriptor.call(this, obj, prop);
};

// 14. 重写 Object.getOwnPropertyNames 来隐藏 webdriver
const originalGetOwnPropertyNames = Object.getOwnPropertyNames;
Object.getOwnPropertyNames = function(obj) {
    const names = originalGetOwnPropertyNames.call(this, obj);
    if (obj === navigator) {
        return names.filter(name => name !== 'webdriver' && name !== 'WebDriver');
    }
    return names;
};

// 15. 重写 Object.keys 来隐藏 webdriver
const originalKeys = Object.keys;
Object.keys = function(obj) {
    const keys = originalKeys.call(this, obj);
    if (obj === navigator) {
        return keys.filter(key => key !== 'webdriver' && key !== 'WebDriver');
    }
    return keys;
};

// 16. 防止通过 'webDriver' (驼峰命名) 检测
if ('webDriver' in navigator) {
    Object.defineProperty(navigator, 'webDriver', { get: () => false, configurable: true, enumerable: false });
}
// 17. 防止通过 'WebDriver' 检测
if ('WebDriver' in navigator) {
    Object.defineProperty(navigator, 'WebDriver', { get: () => false, configurable: true, enumerable: false });
}
"""


# ---------------------------------------------------------------------------
# 浏览器与上下文创建（异步）
# ---------------------------------------------------------------------------


async def create_browser_async(
    playwright: Playwright, headless: bool = True, slow_mo: int = 500
) -> "Browser":
    """创建浏览器实例（异步）。"""
    return await playwright.chromium.launch(
        headless=headless,
        slow_mo=slow_mo,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )


async def create_browser_context_async(
    browser: "Browser",
    viewport_width: int = 1920,
    viewport_height: int = 1080,
    user_agent: Optional[str] = None,
    locale: str = "zh-CN",
    timezone_id: str = "Asia/Shanghai",
    permissions: Optional[List[str]] = None,
    geolocation: Optional[Dict] = None,
    browser_version: Optional[str] = None,
    os_platform: Optional[str] = None,
) -> BrowserContext:
    """创建浏览器上下文（隐私模式，异步）。与 common.browser.create_browser_context 行为一致。"""
    if permissions is None:
        permissions = ["geolocation"]

    if user_agent is None:
        browser_version = browser_version or "120.0.0.0"
        os_platform = os_platform or "Windows NT 10.0; Win64; x64"
        user_agent = (
            f"Mozilla/5.0 ({os_platform}) AppleWebKit/537.36 "
            f"(KHTML, like Gecko) Chrome/{browser_version} Safari/537.36"
        )

    context_options: Dict[str, Any] = {
        "viewport": {"width": viewport_width, "height": viewport_height},
        "user_agent": user_agent,
        "locale": locale,
        "timezone_id": timezone_id,
        "permissions": permissions,
        "java_script_enabled": True,
        "accept_downloads": True,
    }
    if geolocation is not None:
        context_options["geolocation"] = geolocation

    context = await browser.new_context(**context_options)

    # CDP 注入（与 common.browser 一致）
    try:
        temp_page = await context.new_page()
        cdp_session = getattr(temp_page.context, "_cdp_session", None)
        if cdp_session:
            cdp_session.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {
                    "source": """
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
                },
            )
        await temp_page.close()
    except Exception:
        pass

    await context.add_init_script(_ANTIDETECT_INIT_SCRIPT)
    return context


async def create_browser_page_async(context: BrowserContext) -> Page:
    """初始化浏览器页面（异步）。设置与 common.browser.create_browser_page 相同的请求头。"""
    page = await context.new_page()
    await page.set_extra_http_headers(
        {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "max-age=0",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1"
        }
    )
    return page


async def create_browser_context_from_config_async(
    playwright: Playwright, config: Dict[str, Any]
) -> Tuple["Browser", BrowserContext]:
    """根据配置创建浏览器和上下文（异步）。与 common.browser.create_browser_context_from_config 配置键兼容。"""
    browser = await create_browser_async(
        playwright,
        headless=config.get("headless", True),
        slow_mo=config.get("slow_mo", 500),
    )
    user_agent = config.get("user_agent")
    context = await create_browser_context_async(
        browser,
        viewport_width=config.get("viewport_width", 1920),
        viewport_height=config.get("viewport_height", 1080),
        user_agent=user_agent if user_agent else None,
        locale=config.get("locale", "zh-CN"),
        timezone_id=config.get("timezone", "Asia/Shanghai"),
        permissions=config.get("permissions", ["geolocation"]),
    )
    return browser, context


# ---------------------------------------------------------------------------
# 标签页与元素（异步）
# ---------------------------------------------------------------------------


async def open_new_tab_async(context: BrowserContext, url: str = "") -> Page:
    """打开新标签页（可选带上 url）并返回新页面对象（异步）。"""
    page = await context.new_page()
    if url:
        await page.goto(url)
    return page


async def close_tab_async(page: Page) -> None:
    """关闭指定标签页（异步）。"""
    await page.close()


async def close_other_tabs_async(context: BrowserContext, current_page: Page) -> None:
    """关闭除当前 Page 以外的所有标签页（异步）。"""
    for p in context.pages:
        if p != current_page:
            await p.close()


async def close_tabs_on_left_async(context: BrowserContext, current_page: Page) -> None:
    """关闭当前标签左侧所有标签页（异步）。"""
    pages = context.pages
    idx = pages.index(current_page)
    for i in range(idx):
        await pages[i].close()


async def close_tabs_on_right_async(
    context: BrowserContext, current_page: Page
) -> None:
    """关闭当前标签右侧所有标签页（异步）。"""
    pages = context.pages
    idx = pages.index(current_page)
    for i in range(len(pages) - 1, idx, -1):
        await pages[i].close()


async def refresh_tab_async(page: Page) -> None:
    """刷新指定标签页（异步）。"""
    await page.reload()


def select_tab(context: BrowserContext, tab_index: int) -> Page:
    """聚焦指定序号的标签页（返回可操作的 Page）。无 I/O，与 common.browser 一致。"""
    return context.pages[tab_index]


def get_all_tabs(context: BrowserContext) -> list:
    """获取所有标签页 Page 的列表。无 I/O，与 common.browser 一致。"""
    return context.pages


def get_element_by_selector(page: Page, selector: str):
    """根据选择器获取元素（返回 Locator，使用时需 await loc.count() / loc.text_content() 等）。与 common.browser 一致。"""
    return page.locator(selector)


# ---------------------------------------------------------------------------
# 上下文与页面有效性（只读属性，无 await）
# ---------------------------------------------------------------------------


def check_context_valid(context: Optional[BrowserContext]) -> bool:
    """检查浏览器上下文是否有效。与 common.browser 一致。"""
    try:
        if not context:
            return False
        try:
            _ = context.pages
            return True
        except Exception:
            return False
    except Exception:
        return False


def check_page_valid(page: Optional[Page], context: Optional[BrowserContext]) -> bool:
    """检查页面和上下文是否有效。与 common.browser 一致。"""
    try:
        if not check_context_valid(context):
            return False
        if context is None:
            return False
        return page in context.pages
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 资源清理与可中断休眠（异步）
# ---------------------------------------------------------------------------


async def _interruptible_sleep_async(duration: float) -> None:
    """可中断的 sleep（异步），使用 asyncio.sleep，可被 CancelledError 中断。"""
    await asyncio.sleep(duration)


async def safe_close_resource_async(
    resource: Any, resource_name: str, thread_id: int, logger: logging.Logger
) -> bool:
    """安全关闭资源（异步），记录异常但不抛出。与 common.browser.safe_close_resource 接口一致。"""
    if not resource:
        return False
    try:
        if hasattr(resource, "close"):
            await resource.close()
            logger.debug("线程 %s 成功关闭 %s", thread_id, resource_name)
            return True
        logger.warning("线程 %s %s 没有 close 方法", thread_id, resource_name)
        return False
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.warning(
            "线程 %s 关闭 %s 时发生异常（%s）：%s",
            thread_id,
            resource_name,
            type(e).__name__,
            e,
        )
        return False


async def cleanup_browser_resources_async(
    browser: Optional["Browser"],
    context: Optional[BrowserContext],
    page: Optional[Page],
    thread_id: int,
    logger: logging.Logger,
) -> None:
    """清理浏览器资源（异步）：page -> context -> browser。与 common.browser.cleanup_browser_resources 接口一致。"""
    await safe_close_resource_async(page, "页面", thread_id, logger)
    await safe_close_resource_async(context, "上下文", thread_id, logger)
    await safe_close_resource_async(browser, "浏览器", thread_id, logger)


async def recreate_browser_resources_async(
    playwright: Playwright,
    config: Dict[str, Any],
    browser: Optional["Browser"],
    context: Optional[BrowserContext],
    page: Optional[Page],
    thread_id: int,
    logger: Optional[logging.Logger] = None,
) -> Tuple["Browser", BrowserContext, Page]:
    """重新创建浏览器资源（异步）。配置与 common.browser.recreate_browser_resources 一致，含重试与退避。"""
    if logger is None:
        logger = logging.getLogger(__name__)

    await cleanup_browser_resources_async(browser, context, page, thread_id, logger)
    logger.debug("线程 %s 开始重新创建浏览器资源...", thread_id)

    recreate_config = config.copy()
    recreate_config["headless"] = False

    max_retries = config.get("recreate_max_retries", 3)
    retry_interval = config.get("recreate_retry_interval", 1.0)
    backoff_factor = config.get("recreate_backoff_factor", 1.5)
    max_retry_interval = config.get("recreate_max_retry_interval", 10.0)

    last_error: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            if attempt > 0:
                wait_time = min(
                    retry_interval * (backoff_factor ** (attempt - 1)),
                    max_retry_interval,
                )
                logger.warning(
                    "线程 %s 重新创建浏览器资源失败（第 %s 次尝试），等待 %.2f 秒后重试...",
                    thread_id,
                    attempt,
                    wait_time,
                )
                await _interruptible_sleep_async(wait_time)

            new_browser, new_context = await create_browser_context_from_config_async(
                playwright, recreate_config
            )
            new_page = await create_browser_page_async(new_context)

            logger.info(
                "线程 %s 浏览器资源重新创建成功（第 %s 次尝试）", thread_id, attempt + 1
            )
            return new_browser, new_context, new_page

        except asyncio.CancelledError:
            raise
        except Exception as e:
            last_error = e
            err_msg = str(e).lower()
            is_playwright_error = (
                "browsertype.launch" in err_msg and "connection closed" in err_msg
            ) or ("playwright" in err_msg and "connection closed" in err_msg)

            if is_playwright_error:
                logger.error(
                    "线程 %s Playwright 底层连接已断开，无法重新创建浏览器，立即退出。错误：%s - %s",
                    thread_id,
                    type(e).__name__,
                    e,
                )
                raise RuntimeError("Playwright 连接断开，无法重新创建浏览器") from e

            if attempt < max_retries:
                logger.warning(
                    "线程 %s 重新创建浏览器资源失败（第 %s 次尝试，%s）：%s",
                    thread_id,
                    attempt + 1,
                    type(e).__name__,
                    e,
                )
            else:
                logger.error(
                    "线程 %s 重新创建浏览器资源失败（已尝试 %s 次，最终失败：%s）：%s",
                    thread_id,
                    max_retries + 1,
                    type(e).__name__,
                    e,
                )
                raise

    if last_error:
        raise last_error
    raise RuntimeError("浏览器资源重新创建失败：未知错误")


async def handle_browser_error_async(
    error: Exception,
    playwright: Playwright,
    config: Dict[str, Any],
    browser: Optional["Browser"],
    context: Optional[BrowserContext],
    page: Optional[Page],
    thread_id: int,
    page_num: int,
    logger: Optional[logging.Logger] = None,
) -> Tuple[bool, Tuple[Optional["Browser"], Optional[BrowserContext], Optional[Page]]]:
    """处理浏览器错误（异步）：若为浏览器异常则尝试重新创建资源。返回 (should_retry, (browser, context, page))。与 common.browser.handle_browser_error 接口一致。"""
    if logger is None:
        logger = logging.getLogger(__name__)

    if not is_browser_error(error):
        return False, (browser, context, page)

    logger.warning(
        "线程 %s 检测到浏览器异常（%s）：%s，将重新创建浏览器并从页面 %s 继续处理",
        thread_id,
        type(error).__name__,
        error,
        page_num,
    )

    try:
        new_browser, new_context, new_page = await recreate_browser_resources_async(
            playwright, config, browser, context, page, thread_id, logger
        )
        logger.info(
            "线程 %s 浏览器资源重新创建成功，继续处理页面 %s", thread_id, page_num
        )
        return True, (new_browser, new_context, new_page)
    except asyncio.CancelledError:
        raise
    except Exception as recreate_error:
        logger.error(
            "线程 %s 重新创建浏览器失败：%s，跳过页面 %s",
            thread_id,
            recreate_error,
            page_num,
        )
        return False, (None, None, None)


# ---------------------------------------------------------------------------
# 从 common.browser 复用的纯函数（无 I/O）
# ---------------------------------------------------------------------------
# clean_text, validate_url, validate_page_number, build_safe_url,
# is_browser_error, is_browser_connection_error 已在上方 from common.browser 导入。

__all__ = [
    "create_browser_async",
    "create_browser_context_async",
    "create_browser_page_async",
    "create_browser_context_from_config_async",
    "open_new_tab_async",
    "close_tab_async",
    "close_other_tabs_async",
    "close_tabs_on_left_async",
    "close_tabs_on_right_async",
    "refresh_tab_async",
    "select_tab",
    "get_all_tabs",
    "get_element_by_selector",
    "check_context_valid",
    "check_page_valid",
    "safe_close_resource_async",
    "cleanup_browser_resources_async",
    "recreate_browser_resources_async",
    "handle_browser_error_async",
    "clean_text",
    "validate_url",
    "validate_page_number",
    "build_safe_url",
    "is_browser_error",
    "is_browser_connection_error",
]

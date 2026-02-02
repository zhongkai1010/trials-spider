# 与 common.browser 中 create_browser_context 的 add_init_script 一致
import logging
from configparser import ConfigParser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.sync_api import Browser, BrowserContext, Page

from common.constants import (
    BROWSER_HEADLESS,
    BROWSER_LOCALE,
    BROWSER_PAGE_TIMEOUT,
    BROWSER_PERMISSIONS,
    BROWSER_SECTION,
    BROWSER_SLOW_MO,
    BROWSER_TIMEZONE,
    BROWSER_USER_AGENT,
    BROWSER_VIEWPORT_HEIGHT,
    BROWSER_VIEWPORT_WIDTH,
)

ANTIDETECT_INIT_SCRIPT = """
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

# CDP 层级注入脚本（Page.addScriptToEvaluateOnNewDocument 的 source），在 JS 执行前注入
ANTIDETECT_CDP_SCRIPT = """
// CDP 层级注入 - 最高优先级，在 JavaScript 执行前
(function() {
    // 立即移除 webdriver
    Object.defineProperty(navigator, 'webdriver', {
        get: () => false,
        configurable: true,
        enumerable: false
    });
    
    // 删除所有相关属性
    try {
        delete navigator.__proto__.webdriver;
        delete navigator.webdriver;
    } catch(e) {}
    
    // 防止通过 document 检测
    Object.defineProperty(document, '$cdc_', {
        get: () => undefined,
        configurable: true
    });
    Object.defineProperty(document, '$chrome_asyncScriptInfo', {
        get: () => undefined,
        configurable: true
    });
})();
"""

# 页面默认请求头（与常见浏览器一致）
DEFAULT_PAGE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "max-age=0",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-User": "?1",
}


@dataclass
class BrowserConfig:
    """浏览器配置"""

    """是否无头模式运行浏览器"""
    headless: bool = True

    """浏览器慢速模式延迟（毫秒）"""
    slow_mo: int = 500

    """页面超时时间（毫秒）"""
    page_timeout: int = 60000

    """视口宽度（像素）"""
    viewport_width: int = 1920

    """视口高度（像素）"""
    viewport_height: int = 1080

    """语言环境"""
    locale: str = "zh-CN"

    """时区"""
    timezone: str = "Asia/Shanghai"

    """权限"""
    permissions: List[str] = field(default_factory=lambda: ["geolocation"])

    """操作系统平台"""
    os_platform: str = "Windows NT 10.0; Win64; x64"

    """浏览器版本"""
    browser_version: str = "120.0.0.0"

    """用户代理"""
    user_agent: str = (
        f"Mozilla/5.0 ({os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{browser_version} Safari/537.36"
    )

    """地理位置信息"""
    geolocation: Optional[Dict[str, Any]] = None


def browser_config_from_dict(config: Dict[str, Any]) -> BrowserConfig:
    """从配置字典构建 BrowserConfig，用于兼容传入 dict 的调用方。"""
    user_agent = config.get("user_agent")
    if not user_agent:
        os_platform = config.get("os_platform", "Windows NT 10.0; Win64; x64")
        browser_version = config.get("browser_version", "120.0.0.0")
        user_agent = (
            f"Mozilla/5.0 ({os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{browser_version} Safari/537.36"
        )
    return BrowserConfig(
        headless=config.get("headless", True),
        slow_mo=config.get("slow_mo", 500),
        page_timeout=config.get("page_timeout", 60000),
        viewport_width=config.get("viewport_width", 1920),
        viewport_height=config.get("viewport_height", 1080),
        locale=config.get("locale", "zh-CN"),
        timezone=config.get("timezone", "Asia/Shanghai"),
        permissions=config.get("permissions", ["geolocation"]),
        user_agent=user_agent,
        geolocation=config.get("geolocation"),
    )


def load_browser_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> BrowserConfig:
    """从 ConfigParser 构建 BrowserConfig，用于兼容传入 ConfigParser 的调用方。"""
    browser_config = BrowserConfig()
    browser_config.headless = config.getboolean(BROWSER_SECTION, BROWSER_HEADLESS, fallback=True)
    browser_config.slow_mo = config.getint(BROWSER_SECTION, BROWSER_SLOW_MO, fallback=500)
    # config.ini 中 page_timeout 单位为秒，BrowserConfig 与 Playwright 使用毫秒
    browser_config.page_timeout = config.getint(BROWSER_SECTION, BROWSER_PAGE_TIMEOUT, fallback=60) * 1000
    browser_config.viewport_width = config.getint(BROWSER_SECTION, BROWSER_VIEWPORT_WIDTH, fallback=1920)
    browser_config.viewport_height = config.getint(BROWSER_SECTION, BROWSER_VIEWPORT_HEIGHT, fallback=1080)
    browser_config.locale = config.get(BROWSER_SECTION, BROWSER_LOCALE, fallback="zh-CN")
    browser_config.timezone = config.get(BROWSER_SECTION, BROWSER_TIMEZONE, fallback="Asia/Shanghai")
    _perms = config.get(BROWSER_SECTION, BROWSER_PERMISSIONS, fallback="geolocation")
    browser_config.permissions = [s.strip() for s in _perms.split(",") if s.strip()] if _perms else ["geolocation"]
    browser_config.user_agent = config.get(BROWSER_SECTION, BROWSER_USER_AGENT, fallback="")
    # _geo = config.get(BROWSER_SECTION, BROWSER_GEOLOCATION, fallback=None)
    # if _geo and _geo.strip():
    #     try:
    #         geo = json.loads(_geo)
    #         if isinstance(geo, dict) and geo.get("latitude") is not None and geo.get("longitude") is not None:
    #             float(geo["latitude"])
    #             float(geo["longitude"])
    #             browser_config.geolocation = geo
    #         else:
    #             browser_config.geolocation = None
    #     except (json.JSONDecodeError, TypeError, ValueError):
    #         browser_config.geolocation = None
    # else:
    #     browser_config.geolocation = None
    if logger:
        logger.info("    headless: %s", browser_config.headless)
        logger.info("    slow_mo: %d", browser_config.slow_mo)
        logger.info("    page_timeout: %d ms", browser_config.page_timeout)
        logger.info("    viewport: %d x %d", browser_config.viewport_width, browser_config.viewport_height)
        logger.info("    locale: %s", browser_config.locale)
        logger.info("    timezone: %s", browser_config.timezone)
        logger.info("    permissions: %s", browser_config.permissions)
        ua = browser_config.user_agent or ""
        logger.info("    user_agent: %s", ua[:80] + "..." if len(ua) > 80 else ua)
        logger.info("    geolocation: %s", browser_config.geolocation)

    return browser_config


def is_browser_connection_error(error: Exception) -> bool:
    """判断异常是否是浏览器连接异常（用于监听循环等场景）

    Args:
        error: 异常对象

    Returns:
        bool: 如果是浏览器连接异常返回 True，否则返回 False
    """
    error_msg = str(error).lower()
    error_type = type(error).__name__

    # 检查是否是浏览器连接相关的异常
    return (
        any(
            keyword in error_msg
            for keyword in [
                "connection closed",
                "target closed",
                "browser",
                "context",
                "disconnected",
                "closed",
            ]
        )
        or "TargetClosed" in error_type
        or "BrowserContext" in error_type
    )


def safe_close_resource(resource, resource_name: str, thread_id: int, logger) -> bool:
    """安全关闭资源，记录异常但不抛出

    优化点 #20 - 资源清理不完整：提供统一的资源关闭函数，确保资源被正确清理。

    Args:
        resource: 要关闭的资源对象（page, context, browser）
        resource_name: 资源名称（用于日志）
        thread_id: 线程ID（用于日志）
        logger: 日志记录器

    Returns:
        bool: 是否成功关闭（True=成功，False=失败或资源为None）
    """
    if not resource:
        return False

    try:
        # 检查资源是否已关闭（通过检查是否有 close 方法）
        if hasattr(resource, "close"):
            resource.close()
            logger.debug(f"线程 {thread_id} 成功关闭 {resource_name}")
            return True
        else:
            logger.warning(f"线程 {thread_id} {resource_name} 没有 close 方法")
            return False
    except KeyboardInterrupt:
        # 用户中断，重新抛出，让上层处理
        raise
    except Exception as e:
        # 记录异常但不抛出，确保其他资源也能被清理
        error_type = type(e).__name__
        error_msg = str(e)
        logger.warning(f"线程 {thread_id} 关闭 {resource_name} 时发生异常（{error_type}）：{error_msg}")
        return False


def cleanup_browser_resources(
    browser: Optional["Browser"],
    context: Optional[BrowserContext],
    page: Optional[Page],
    thread_id: int,
    logger,
) -> None:
    """清理浏览器资源（按正确顺序关闭：page -> context -> browser）

    优化点 #20 - 资源清理不完整：使用统一的资源清理函数，确保所有资源都被正确清理。

    Args:
        browser: 浏览器对象（可能已关闭）
        context: 上下文对象（可能已关闭）
        page: 页面对象（可能已关闭）
        thread_id: 线程ID（用于日志）
        logger: 日志记录器
    """
    # 按正确顺序关闭：先关闭页面，再关闭上下文，最后关闭浏览器
    # 这样可以避免因依赖关系导致的清理失败

    # 1. 关闭页面
    safe_close_resource(page, "页面", thread_id, logger)

    # 2. 关闭上下文（会自动关闭所有关联的页面）
    safe_close_resource(context, "上下文", thread_id, logger)

    # 3. 关闭浏览器（会自动关闭所有关联的上下文）
    safe_close_resource(browser, "浏览器", thread_id, logger)


async def save_page_async(page: Any, filename: str, save_dir: Path) -> str:
    """保存页面内容到文件（异步）。"""
    save_dir.mkdir(parents=True, exist_ok=True)
    content = await page.content()
    filepath = save_dir / f"{filename}.html"
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    return str(filepath)

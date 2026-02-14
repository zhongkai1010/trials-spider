# 与 common.browser 中 create_browser_context 的 add_init_script 一致
import logging
from configparser import ConfigParser
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from playwright.sync_api import Browser, BrowserContext, Page

from common.constants import (
    BROWSER_HEADLESS,
    BROWSER_IGNORE_HTTPS_ERRORS,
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

// 9a. 修改 navigator.plugins
Object.defineProperty(navigator, 'plugins', {
    get: () => [1, 2, 3, 4, 5],
    configurable: true,
    enumerable: true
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

    """是否忽略 HTTPS 证书错误（如证书过期、日期无效），仅在对端证书不可信时使用"""
    ignore_https_errors: bool = False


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
    browser_config.ignore_https_errors = config.getboolean(
        BROWSER_SECTION, BROWSER_IGNORE_HTTPS_ERRORS, fallback=False
    )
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
        logger.info("  无头模式: %s", browser_config.headless)
        logger.info("  慢速模式: %d ms", browser_config.slow_mo)
        logger.info("  页面超时: %d ms", browser_config.page_timeout)
        logger.info("  视口尺寸: %d x %d", browser_config.viewport_width, browser_config.viewport_height)
        logger.info("  语言区域: %s", browser_config.locale)
        logger.info("  时区: %s", browser_config.timezone)
        logger.info("  权限: %s", browser_config.permissions)
        ua = browser_config.user_agent or ""
        logger.info("  User-Agent: %s", ua[:80] + "..." if len(ua) > 80 else ua)
        logger.info("  地理位置: %s", browser_config.geolocation)

    return browser_config

"""浏览器操作工具模块

提供 Playwright 浏览器和页面的创建、管理等功能，包括浏览器上下文创建、
页面初始化、标签页管理等工具函数。
"""

import html
import re
from typing import Dict, List, Optional

from playwright.sync_api import Page, Playwright, BrowserContext


def create_browser(playwright: Playwright, headless: bool = True, slow_mo: int = 500):
    """
    创建浏览器实例

    Args:
        playwright: Playwright 对象
        headless: 是否使用无头模式（True=后台运行，False=显示浏览器窗口）
        slow_mo: 操作延迟（毫秒，模拟人类操作速度）

    Returns:
        Browser: 浏览器实例对象
    """
    # 配置浏览器参数 - 模拟真实浏览器
    browser = playwright.chromium.launch(
        headless=headless,
        slow_mo=slow_mo,
        args=[
            "--disable-blink-features=AutomationControlled",  # 移除自动化标识
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )

    return browser


def create_browser_context(
    browser,
    viewport_width: int = 1920,
    viewport_height: int = 1080,
    user_agent: Optional[str] = None,
    locale: str = "zh-CN",
    timezone_id: str = "Asia/Shanghai",
    permissions: Optional[List[str]] = None,
    geolocation: Optional[Dict] = None,
    browser_version: Optional[str] = None,
    os_platform: Optional[str] = None,
):
    """
    创建浏览器上下文（隐私模式 - 独立模式）

    每个上下文完全独立，类似于浏览器的隐身窗口：
    - 每个上下文拥有独立的 cookie、localStorage、sessionStorage
    - 上下文之间互不干扰，数据完全隔离
    - 关闭上下文后，相关的浏览数据会自动清除
    - 适合需要完全隔离数据的场景

    Args:
        browser: 浏览器实例对象
        viewport_width: 视口宽度（像素）
        viewport_height: 视口高度（像素）
        user_agent: User-Agent 字符串，默认为 Chrome 120.0.0.0
        locale: 语言环境（如：zh-CN, en-US）
        timezone_id: 时区（如：Asia/Shanghai, America/New_York）
        permissions: 权限列表（如：["geolocation", "notifications"]）
        geolocation: 地理位置信息，格式：{"latitude": 39.9042, "longitude": 116.4074, "accuracy": 100}
        browser_version: 浏览器版本（如：120.0.0.0），如果不提供则从 User-Agent 解析
        os_platform: 操作系统平台（如：Windows, Mac, Linux），如果不提供则从 User-Agent 解析

    Returns:
        BrowserContext: 浏览器上下文对象（隐私模式）
    """
    # 默认权限
    if permissions is None:
        permissions = ["geolocation"]

    # 构建 User-Agent（根据浏览器版本和操作系统）
    if user_agent is None:
        # 默认浏览器版本
        if browser_version is None:
            browser_version = "120.0.0.0"

        # 默认操作系统平台
        if os_platform is None:
            os_platform = "Windows NT 10.0; Win64; x64"

        # 构建 User-Agent
        user_agent = (
            f"Mozilla/5.0 ({os_platform}) AppleWebKit/537.36 "
            f"(KHTML, like Gecko) Chrome/{browser_version} Safari/537.36"
        )

    # 准备上下文参数（隐私模式 - 不加载共享数据）
    context_options = {
        "viewport": {"width": viewport_width, "height": viewport_height},
        "user_agent": user_agent,
        "locale": locale,
        "timezone_id": timezone_id,
        "permissions": permissions,
        "java_script_enabled": True,  # 启用 JavaScript
        "accept_downloads": True,  # 允许下载
    }

    # 添加地理位置信息（如果提供）
    if geolocation is not None:
        context_options["geolocation"] = geolocation

    # 创建浏览器上下文
    context = browser.new_context(**context_options)

    # 使用 CDP (Chrome DevTools Protocol) 在更低层级注入脚本（最高优先级）
    # 这需要在页面创建前执行
    try:
        # 创建一个临时页面来访问 CDP
        temp_page = context.new_page()
        # Playwright 通过 page 对象访问 CDP（使用 getattr 避免访问私有属性的警告）
        cdp_session = getattr(temp_page.context, "_cdp_session", None)
        if cdp_session:
            # 使用 CDP 在页面加载前注入脚本（最高优先级）
            cdp_session.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {
                    "source": """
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
                },
            )
        temp_page.close()
    except Exception:
        # 如果 CDP 失败，继续使用普通方式
        pass

    # 在上下文中添加额外的脚本，模拟真实浏览器请求
    context.add_init_script(
        """
        // ============ WebDriver 反检测脚本 ============
        // 注意：这个脚本在 CDP 注入之后执行，作为双重保护
        
        // 1. 移除 webdriver 标识（关键：必须设置为 false，不能是 undefined）
        // 使用 Object.getOwnPropertyDescriptor 检测是否已经定义
        const webdriverDesc = Object.getOwnPropertyDescriptor(navigator, 'webdriver');
        if (!webdriverDesc || webdriverDesc.get) {
            // 只有在没有定义或已经有 getter 时才重新定义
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
            app: {
                isInstalled: false
            }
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
        
        // 8. 防止通过 navigator.plugins 检测（保持原样，不修改）
        // navigator.plugins 必须是 PluginArray 类型，不能简单替换
        
        // 9. 修改 navigator.languages
        Object.defineProperty(navigator, 'languages', {
            get: () => ['zh-CN', 'zh', 'en', 'en-US'],
            configurable: true
        });
        
        // 10. 防止通过 document.$cdc_ 或 document.$chrome_asyncScriptInfo 检测
        Object.defineProperty(document, '$cdc_', {
            get: () => undefined,
            configurable: true
        });
        Object.defineProperty(document, '$chrome_asyncScriptInfo', {
            get: () => undefined,
            configurable: true
        });
        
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
                return {
                    value: false,
                    writable: false,
                    enumerable: false,
                    configurable: true
                };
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
            Object.defineProperty(navigator, 'webDriver', {
                get: () => false,
                configurable: true,
                enumerable: false
            });
        }
        
        // 17. 防止通过 'WebDriver' 检测
        if ('WebDriver' in navigator) {
            Object.defineProperty(navigator, 'WebDriver', {
                get: () => false,
                configurable: true,
                enumerable: false
            });
        }
    """
    )

    return context


def create_browser_page(context):
    """
    初始化浏览器页面

    Args:
        context: Playwright 浏览器上下文

    Returns:
        Page: 配置好的页面对象
    """
    # 创建新页面
    page = context.new_page()

    # 设置额外的请求头
    page.set_extra_http_headers(
        {
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,*/*;q=0.8"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
        }
    )

    return page


def open_new_tab(context: BrowserContext, url: str = "") -> Page:
    """
    打开新标签页（可选带上url）并返回新页面对象
    """
    page = context.new_page()
    if url:
        page.goto(url)
    return page


def close_tab(page: Page):
    """
    关闭指定标签页。
    如果要关闭当前页，传入当前Page即可。
    """
    page.close()


def close_other_tabs(context: BrowserContext, current_page: Page):
    """
    关闭除当前Page以外的所有标签页。
    """
    for page in context.pages:
        if page != current_page:
            page.close()


def close_tabs_on_left(context: BrowserContext, current_page: Page):
    """
    关闭当前标签左侧所有标签页（顺序以 context.pages 顺序为准）。
    """
    pages = context.pages
    idx = pages.index(current_page)
    for i in range(idx):
        pages[i].close()


def close_tabs_on_right(context: BrowserContext, current_page: Page):
    """
    关闭当前标签右侧所有标签页（顺序以 context.pages 顺序为准）。
    """
    pages = context.pages
    idx = pages.index(current_page)
    for i in range(len(pages) - 1, idx, -1):
        pages[i].close()


def refresh_tab(page: Page):
    """
    刷新指定标签页。
    """
    page.reload()


def select_tab(context: BrowserContext, tab_index: int) -> Page:
    """
    聚焦指定序号的标签页（返回可操作的Page）。
    注意 Playwright 没有类似显式'选中'概念，返回Page操作即可。
    """
    return context.pages[tab_index]


def get_all_tabs(context: BrowserContext) -> list:
    """
    获取所有标签页Page的列表。
    """
    return context.pages


def get_element_by_selector(page: Page, selector: str):
    """
    根据选择器获取元素

    Args:
        page: Playwright 页面对象
        selector: 选择器

    Returns:
        ElementHandle: 元素对象
    """
    return page.locator(selector)


def clean_text(text: str) -> str:
    """
    清理文本内容：去除首尾空格，处理 HTML 特殊字符

    Args:
        text: 原始文本

    Returns:
        str: 清理后的文本
    """
    if not text:
        return ""

    # 去除首尾空格
    cleaned = text.strip()

    # 处理 HTML 特殊字符
    cleaned = html.unescape(cleaned)

    # 替换多个连续空格为单个空格
    cleaned = re.sub(r"\s+", " ", cleaned)

    return cleaned

"""浏览器操作工具模块

提供 Playwright 浏览器和页面的创建、管理等功能，包括浏览器上下文创建、
页面初始化、标签页管理等工具函数。
- URL 格式验证
- 页码验证
- 安全 URL 构建（防止 URL 注入）
- 浏览器资源管理（创建、验证、清理）
- 浏览器错误处理
"""

import html
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING
from urllib.parse import urlparse, urlencode

from playwright.sync_api import Page, Playwright, BrowserContext

if TYPE_CHECKING:
    from playwright.sync_api import Browser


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


def create_browser_page(context: BrowserContext) -> Page:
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


def validate_url(url: str) -> Tuple[bool, str]:
    """验证 URL 格式

    优化点 #19 - 输入验证不足：提供 URL 格式验证，确保 URL 安全性。

    Args:
        url: URL 字符串

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    if not url or not url.strip():
        return False, "URL 不能为空"

    url = url.strip()

    try:
        result = urlparse(url)
        if not result.scheme:
            return False, "URL 必须包含协议（如 http:// 或 https://）"
        if not result.netloc:
            return False, "URL 必须包含域名或 IP 地址"
        if result.scheme not in ["http", "https"]:
            return False, f"不支持的协议: {result.scheme}，仅支持 http 和 https"
        return True, ""
    except Exception as e:
        return False, f"URL 解析失败: {str(e)}"


def validate_page_number(
    page_num: Any, min_page: int = 1, max_page: int = 100000
) -> Tuple[bool, str]:
    """验证页码

    优化点 #19 - 输入验证不足：提供页码验证，确保页码在合理范围内。

    Args:
        page_num: 页码（接受任何类型，运行时验证）
        min_page: 最小页码（默认 1）
        max_page: 最大页码（默认 100000）

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    if not isinstance(page_num, int):
        return False, f"页码必须是整数，当前类型: {type(page_num).__name__}"
    if page_num < min_page:
        return False, f"页码必须大于等于 {min_page}，当前值: {page_num}"
    if page_num > max_page:
        return False, f"页码必须小于等于 {max_page}，当前值: {page_num}"
    return True, ""


def build_safe_url(base_url: str, params: dict) -> Tuple[bool, str, str]:
    """安全地构建 URL（防止 URL 注入）

    优化点 #19 - 输入验证不足：使用 urlencode 安全地编码 URL 参数，防止 URL 注入攻击。

    Args:
        base_url: 基础 URL
        params: URL 参数字典

    Returns:
        Tuple[bool, str, str]: (是否成功, 完整 URL 或空字符串, 错误信息)
    """
    # 验证基础 URL
    valid, error = validate_url(base_url)
    if not valid:
        return False, "", f"基础 URL 验证失败: {error}"

    try:
        # 使用 urlencode 安全地编码参数
        query_string = urlencode(params)
        full_url = f"{base_url}?{query_string}"
        return True, full_url, ""
    except Exception as e:
        return False, "", f"URL 构建失败: {str(e)}"


# =============================================================================
# 浏览器错误检测函数
# =============================================================================


def is_browser_error(error: Exception) -> bool:
    """判断异常是否是浏览器相关的错误

    Args:
        error: 异常对象

    Returns:
        bool: 如果是浏览器相关错误返回 True，否则返回 False
    """
    error_msg = str(error).lower()
    error_type = type(error).__name__

    # 检查是否是浏览器相关的异常
    return (
        any(
            keyword in error_msg
            for keyword in [
                "browser",
                "context",
                "target closed",
                "connection",
                "closed",
                "disconnected",
            ]
        )
        or "TargetClosed" in error_type
        or "BrowserContext" in error_type
    )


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


def _interruptible_sleep(duration: float) -> None:
    """可中断的 sleep，确保能响应 SystemExit

    将长 sleep 拆分为多个短 sleep，确保能响应 SystemExit 和 KeyboardInterrupt。

    Args:
        duration: 休眠时长（秒）
    """
    # 将长 sleep 拆分为多个短 sleep，确保能响应 SystemExit
    sleep_interval = 0.5  # 每次 sleep 0.5 秒
    elapsed = 0.0

    while elapsed < duration:
        remaining = duration - elapsed
        sleep_time = min(sleep_interval, remaining)
        try:
            time.sleep(sleep_time)
            elapsed += sleep_time
        except (KeyboardInterrupt, SystemExit):
            # 如果收到退出信号，立即重新抛出
            raise


# =============================================================================
# 浏览器资源管理函数
# =============================================================================


def create_browser_context_from_config(
    playwright: Playwright, config: Dict[str, Any]
) -> Tuple["Browser", BrowserContext]:
    """根据配置创建浏览器和上下文

    提供统一的浏览器创建接口，从配置字典中读取参数并创建浏览器和上下文。
    适用于 scraper、download 等模块。

    Args:
        playwright: Playwright 实例
        config: 配置字典，包含以下可选键：
            - headless: 是否无头模式（默认 True）
            - slow_mo: 操作延迟（毫秒，默认 500）
            - viewport_width: 视口宽度（默认 1920）
            - viewport_height: 视口高度（默认 1080）
            - user_agent: User-Agent 字符串（可选）
            - locale: 语言环境（默认 "zh-CN"）
            - timezone: 时区（默认 "Asia/Shanghai"）
            - permissions: 权限列表（默认 ["geolocation"]）

    Returns:
        tuple: (browser, context) - 浏览器和上下文对象
    """
    browser = create_browser(
        playwright,
        headless=config.get("headless", True),
        slow_mo=config.get("slow_mo", 500),
    )

    user_agent = config.get("user_agent")
    context = create_browser_context(
        browser,
        viewport_width=config.get("viewport_width", 1920),
        viewport_height=config.get("viewport_height", 1080),
        user_agent=user_agent if user_agent else None,
        locale=config.get("locale", "zh-CN"),
        timezone_id=config.get("timezone", "Asia/Shanghai"),
        permissions=config.get("permissions", ["geolocation"]),
    )

    return browser, context


def check_context_valid(context: Optional[BrowserContext]) -> bool:
    """检查浏览器上下文是否有效

    Args:
        context: 浏览器上下文对象

    Returns:
        bool: 如果上下文有效返回 True，否则返回 False
    """
    try:
        if not context:
            return False

        # 尝试访问 context.pages 来检查 context 是否正常
        try:
            context.pages  # 如果 context 已关闭会抛出异常
            return True
        except Exception:
            return False
    except Exception:
        return False


def check_page_valid(page: Optional[Page], context: Optional[BrowserContext]) -> bool:
    """检查页面和上下文是否有效

    Args:
        page: 页面对象
        context: 上下文对象

    Returns:
        bool: 如果页面和上下文有效返回 True，否则返回 False
    """
    try:
        # 检查 context 是否有效
        if not check_context_valid(context):
            return False

        # 检查页面是否在 context.pages 中
        try:
            if context is None:
                return False
            pages_list = context.pages
            if page not in pages_list:
                return False
            return True
        except Exception:
            return False
    except Exception:
        return False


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
        logger.warning(
            f"线程 {thread_id} 关闭 {resource_name} 时发生异常（{error_type}）：{error_msg}"
        )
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


def recreate_browser_resources(
    playwright: Playwright,
    config: Dict[str, Any],
    browser: Optional["Browser"],
    context: Optional[BrowserContext],
    page: Optional[Page],
    thread_id: int,
) -> Tuple["Browser", BrowserContext, Page]:
    """重新创建浏览器资源（浏览器、上下文、页面）

    优化点 #20 - 资源清理不完整：使用统一的资源清理函数，确保旧资源被正确清理。

    Args:
        playwright: Playwright 实例
        config: 浏览器配置字典
        browser: 旧的浏览器对象（可能已关闭）
        context: 旧的上下文对象（可能已关闭）
        page: 旧的页面对象（可能已关闭）
        thread_id: 线程ID（用于日志）

    Returns:
        tuple: (browser, context, page) 新创建的浏览器资源

    Raises:
        Exception: 如果重新创建浏览器资源失败
    """
    logger = logging.getLogger(__name__)

    # 清理旧的浏览器资源（使用统一的清理函数，确保所有资源都被正确清理）
    logger.debug(f"线程 {thread_id} 开始清理旧的浏览器资源...")
    cleanup_browser_resources(browser, context, page, thread_id, logger)

    # 创建配置副本，强制将 headless 设置为 False
    recreate_config = config.copy()
    recreate_config["headless"] = False

    # 从配置中获取重试参数，使用默认值
    max_retries = config.get("recreate_max_retries", 3)
    retry_interval = config.get("recreate_retry_interval", 1.0)
    backoff_factor = config.get("recreate_backoff_factor", 1.5)
    max_retry_interval = config.get("recreate_max_retry_interval", 10.0)

    # 优化点 #5 - 浏览器重启重试机制：添加重试循环
    last_error = None
    for attempt in range(max_retries + 1):  # +1 因为第一次尝试不算重试
        try:
            if attempt > 0:
                # 计算重试间隔（指数退避）
                wait_time = min(
                    retry_interval * (backoff_factor ** (attempt - 1)),
                    max_retry_interval,
                )
                logger.warning(
                    f"线程 {thread_id} 重新创建浏览器资源失败（第 {attempt} 次尝试），"
                    f"等待 {wait_time:.2f} 秒后重试..."
                )
                # 使用可中断的 sleep，确保能响应 SystemExit
                _interruptible_sleep(wait_time)

            new_browser, new_context = create_browser_context_from_config(
                playwright, recreate_config
            )

            new_page: Page = create_browser_page(new_context)

            logger.info(
                f"线程 {thread_id} 浏览器资源重新创建成功（第 {attempt + 1} 次尝试）"
            )
            return new_browser, new_context, new_page

        except SystemExit:
            # 重新创建过程中检测到停止请求，立即退出
            raise
        except Exception as e:
            last_error = e
            error_type = type(e).__name__
            error_msg = str(e).lower()

            # 检查是否是 Playwright 底层连接错误
            is_playwright_error = (
                "browsertype.launch" in error_msg and "connection closed" in error_msg
            ) or ("playwright" in error_msg and "connection closed" in error_msg)

            # 如果是 Playwright 连接错误，立即失败，不要重试
            if is_playwright_error:
                logger.error(
                    f"线程 {thread_id} Playwright 底层连接已断开，"
                    f"无法重新创建浏览器，立即退出。错误：{error_type} - {str(e)}"
                )
                # 清理可能已创建的部分资源（使用局部变量，如果存在）
                if (
                    "new_browser" in locals()
                    and "new_context" in locals()
                    and "new_page" in locals()
                ):
                    cleanup_browser_resources(
                        new_browser, new_context, new_page, thread_id, logger
                    )
                # 立即抛出异常，不重试
                raise RuntimeError("Playwright 连接断开，无法重新创建浏览器") from e

            # 记录错误信息
            if attempt < max_retries:
                logger.warning(
                    f"线程 {thread_id} 重新创建浏览器资源失败（第 {attempt + 1} 次尝试，"
                    f"{error_type}）：{str(e)}"
                )
                # 清理可能已创建的部分资源（使用局部变量，如果存在）
                if (
                    "new_browser" in locals()
                    and "new_context" in locals()
                    and "new_page" in locals()
                ):
                    cleanup_browser_resources(
                        new_browser, new_context, new_page, thread_id, logger
                    )
            else:
                # 最后一次尝试失败
                logger.error(
                    f"线程 {thread_id} 重新创建浏览器资源失败（已尝试 {max_retries + 1} 次，"
                    f"最终失败：{error_type}）：{str(e)}"
                )
                # 清理可能已创建的部分资源（使用局部变量，如果存在）
                if (
                    "new_browser" in locals()
                    and "new_context" in locals()
                    and "new_page" in locals()
                ):
                    cleanup_browser_resources(
                        new_browser, new_context, new_page, thread_id, logger
                    )
                # 重新抛出异常
                raise

    # 理论上不会到达这里，但为了类型检查
    if last_error:
        raise last_error
    raise RuntimeError("浏览器资源重新创建失败：未知错误")


def handle_browser_error(
    error: Exception,
    playwright: Playwright,
    config: Dict[str, Any],
    browser: Optional["Browser"],
    context: Optional[BrowserContext],
    page: Optional[Page],
    thread_id: int,
    page_num: int,
) -> tuple[bool, tuple]:
    """处理浏览器错误，如果检测到浏览器异常则重新创建资源

    提供统一的浏览器错误处理机制，自动检测浏览器相关错误并重新创建资源。

    Args:
        error: 异常对象
        playwright: Playwright 实例
        config: 浏览器配置字典
        browser: 当前的浏览器对象
        context: 当前的上下文对象
        page: 当前的页面对象
        thread_id: 线程ID
        page_num: 当前处理的页码

    Returns:
        tuple: (should_retry, (browser, context, page))
            - should_retry: 是否应该重试当前页面（True=重试，False=跳过）
            - (browser, context, page): 新的浏览器资源（如果重新创建成功）
    """
    logger = logging.getLogger(__name__)

    if not is_browser_error(error):
        # 不是浏览器错误，返回 False 表示不重试
        return False, (browser, context, page)

    error_type = type(error).__name__
    error_msg = str(error)

    logger.warning(
        f"线程 {thread_id} 检测到浏览器异常（{error_type}）：{error_msg}，"
        f"将重新创建浏览器并从页面 {page_num} 继续处理"
    )

    try:
        # 重新创建浏览器资源
        new_browser, new_context, new_page = recreate_browser_resources(
            playwright, config, browser, context, page, thread_id
        )
        logger.info(f"线程 {thread_id} 浏览器资源重新创建成功，继续处理页面 {page_num}")
        # 返回 True 表示应该重试当前页面
        return True, (new_browser, new_context, new_page)
    except SystemExit:
        # 重新创建过程中检测到停止请求，重新抛出
        raise
    except KeyboardInterrupt:
        # 重新创建过程中检测到用户中断，重新抛出
        raise
    except Exception as recreate_error:
        # 重新创建失败，记录错误
        logger.error(
            f"线程 {thread_id} 重新创建浏览器失败：{recreate_error}，"
            f"跳过页面 {page_num}"
        )
        # 返回 False 表示不重试，跳过当前页面
        # 注意：返回 None 表示资源已损坏，下次循环时会尝试重新创建
        return False, (None, None, None)

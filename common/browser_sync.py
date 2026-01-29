"""浏览器操作工具模块

提供 Playwright 浏览器和页面的创建、管理等功能，包括浏览器上下文创建、
页面初始化、标签页管理等工具函数。
- URL 格式验证
- 页码验证
- 安全 URL 构建（防止 URL 注入）
- 浏览器资源管理（创建、验证、清理）
- 浏览器错误处理
"""

from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING
from urllib.parse import urlparse, urlencode

from playwright.sync_api import Page, Playwright, BrowserContext

from common.browser import ANTIDETECT_INIT_SCRIPT, BrowserConfig

if TYPE_CHECKING:
    from playwright.sync_api import Browser


def _dict_to_browser_config(config: Dict[str, Any]) -> BrowserConfig:
    """将通用配置字典转换为 BrowserConfig 对象。"""
    return BrowserConfig(
        headless=config.get("headless", True),
        slow_mo=config.get("slow_mo", 500),
        page_timeout=config.get("page_timeout", 60000),
        viewport_width=config.get("viewport_width", 1920),
        viewport_height=config.get("viewport_height", 1080),
        locale=config.get("locale", "zh-CN"),
        timezone=config.get("timezone", "Asia/Shanghai"),
        permissions=config.get("permissions", ["geolocation"]),
    )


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
            f"Mozilla/5.0 ({os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{browser_version} Safari/537.36"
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
    context.add_init_script(ANTIDETECT_INIT_SCRIPT)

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
                "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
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


def validate_page_number(page_num: Any, min_page: int = 1, max_page: int = 100000) -> Tuple[bool, str]:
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
    browser_config = _dict_to_browser_config(config)

    browser = create_browser(
        playwright,
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
    )

    user_agent = config.get("user_agent")
    context = create_browser_context(
        browser,
        viewport_width=browser_config.viewport_width,
        viewport_height=browser_config.viewport_height,
        user_agent=user_agent if user_agent else None,
        locale=browser_config.locale,
        timezone_id=browser_config.timezone,
        permissions=browser_config.permissions,
    )

    return browser, context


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

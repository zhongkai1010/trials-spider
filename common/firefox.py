"""Firefox 浏览器上下文工具模块

提供 Firefox 浏览器上下文的创建功能，支持：
1. new_context() - 创建新的浏览器上下文（独立模式）
2. launch_persistent_context() - 启动持久化上下文（共享用户数据目录）
"""

from typing import Dict, List, Optional

from playwright.sync_api import Browser, BrowserContext, Playwright


def _inject_anti_detection_scripts(context: BrowserContext):
    """
    注入反检测脚本到 Firefox 浏览器上下文

    Args:
        context: 浏览器上下文对象
    """
    # Firefox 不使用 CDP，但可以使用 add_init_script 在页面加载前注入脚本

    # 在上下文中添加额外的脚本，模拟真实浏览器请求
    context.add_init_script(
        """
        // ============ Firefox WebDriver 反检测脚本 ============
        
        // 1. 移除 webdriver 标识（关键：必须设置为 false）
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
        
        // 5. 删除所有包含 webdriver 相关关键词的 window 属性
        Object.keys(window).forEach(key => {
            if (key.toLowerCase().includes('selenium') || 
                key.toLowerCase().includes('webdriver') ||
                key.toLowerCase().includes('driver')) {
                try {
                    delete window[key];
                } catch (e) {}
            }
        });
        
        // 6. Firefox 特有的反检测
        // Firefox 没有 chrome 对象，但需要防止检测其他自动化特征
        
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
        
        // 8. 修改 navigator.languages
        Object.defineProperty(navigator, 'languages', {
            get: () => ['zh-CN', 'zh', 'en', 'en-US'],
            configurable: true
        });
        
        // 9. Firefox 特有：防止通过 navigator.buildID 检测
        if ('buildID' in navigator) {
            Object.defineProperty(navigator, 'buildID', {
                get: () => navigator.buildID || '20230101000000',
                configurable: true
            });
        }
        
        // 10. Firefox 特有：防止通过 navigator.mozApps 检测
        if (navigator.mozApps) {
            // 保持 mozApps 存在，但确保它是正常的
            Object.defineProperty(navigator, 'mozApps', {
                get: () => navigator.mozApps,
                configurable: true
            });
        }
        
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


def new_context(
    browser: Browser,
    viewport_width: int = 1920,
    viewport_height: int = 1080,
    user_agent: Optional[str] = None,
    locale: str = "zh-CN",
    timezone_id: str = "Asia/Shanghai",
    permissions: Optional[List[str]] = None,
    geolocation: Optional[Dict] = None,
    firefox_version: Optional[str] = None,
    os_platform: Optional[str] = None,
) -> BrowserContext:
    """
    创建新的 Firefox 浏览器上下文（独立模式）

    每个上下文完全独立，类似于浏览器的隐身窗口：
    - 每个上下文拥有独立的 cookie、localStorage、sessionStorage
    - 上下文之间互不干扰，数据完全隔离
    - 关闭上下文后，相关的浏览数据会自动清除
    - 适合需要完全隔离数据的场景

    Args:
        browser: Firefox 浏览器实例对象
        viewport_width: 视口宽度（像素），默认 1920
        viewport_height: 视口高度（像素），默认 1080
        user_agent: User-Agent 字符串，默认为 Firefox 121.0
        locale: 语言环境（如：zh-CN, en-US），默认 "zh-CN"
        timezone_id: 时区（如：Asia/Shanghai, America/New_York），默认 "Asia/Shanghai"
        permissions: 权限列表（如：["geolocation", "notifications"]），默认 ["geolocation"]
        geolocation: 地理位置信息，格式：{"latitude": 39.9042, "longitude": 116.4074, "accuracy": 100}
        firefox_version: Firefox 版本（如：121.0），如果不提供则从 User-Agent 解析
        os_platform: 操作系统平台（如：Windows NT 10.0; Win64; x64），如果不提供则从 User-Agent 解析

    Returns:
        BrowserContext: Firefox 浏览器上下文对象（独立模式）

    Example:
        ```python
        from playwright.sync_api import sync_playwright
        from common.firefox import new_context

        with sync_playwright() as playwright:
            browser = playwright.firefox.launch(headless=False)
            context = new_context(
                browser,
                viewport_width=1920,
                viewport_height=1080,
                locale="zh-CN",
                geolocation={"latitude": 39.9042, "longitude": 116.4074, "accuracy": 100}
            )
            page = context.new_page()
            page.goto("https://example.com")
        ```
    """
    # 默认权限
    if permissions is None:
        permissions = ["geolocation"]

    # 构建 User-Agent（根据 Firefox 版本和操作系统）
    if user_agent is None:
        # 默认 Firefox 版本
        if firefox_version is None:
            firefox_version = "121.0"

        # 默认操作系统平台
        if os_platform is None:
            os_platform = "Windows NT 10.0; Win64; x64"

        # 构建 Firefox User-Agent
        user_agent = (
            f"Mozilla/5.0 ({os_platform}; rv:{firefox_version}) "
            f"Gecko/20100101 Firefox/{firefox_version}"
        )

    # 准备上下文参数（独立模式）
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

    # 注入反检测脚本
    _inject_anti_detection_scripts(context)

    return context


def launch_persistent_context(
    playwright: Playwright,
    user_data_dir: str,
    headless: bool = True,
    slow_mo: int = 500,
    viewport_width: int = 1920,
    viewport_height: int = 1080,
    user_agent: Optional[str] = None,
    locale: str = "zh-CN",
    timezone_id: str = "Asia/Shanghai",
    permissions: Optional[List[str]] = None,
    geolocation: Optional[Dict] = None,
    firefox_version: Optional[str] = None,
    os_platform: Optional[str] = None,
    **kwargs,
) -> BrowserContext:
    """
    启动 Firefox 浏览器的持久化上下文（共享用户数据目录）

    持久化上下文会保存用户数据到指定目录：
    - 多个上下文可以共享相同的 cookie、localStorage、sessionStorage
    - 数据会持久化保存，关闭上下文后不会自动清除
    - 适合需要保持登录状态或共享数据的场景
    - 适合需要跨会话共享数据的场景

    Args:
        playwright: Playwright 对象
        user_data_dir: 用户数据目录路径（用于保存 cookie、localStorage 等）
        headless: 是否使用无头模式（True=后台运行，False=显示浏览器窗口），默认 True
        slow_mo: 操作延迟（毫秒，模拟人类操作速度），默认 500
        viewport_width: 视口宽度（像素），默认 1920
        viewport_height: 视口高度（像素），默认 1080
        user_agent: User-Agent 字符串，默认为 Firefox 121.0
        locale: 语言环境（如：zh-CN, en-US），默认 "zh-CN"
        timezone_id: 时区（如：Asia/Shanghai, America/New_York），默认 "Asia/Shanghai"
        permissions: 权限列表（如：["geolocation", "notifications"]），默认 ["geolocation"]
        geolocation: 地理位置信息，格式：{"latitude": 39.9042, "longitude": 116.4074, "accuracy": 100}
        firefox_version: Firefox 版本（如：121.0），如果不提供则从 User-Agent 解析
        os_platform: 操作系统平台（如：Windows NT 10.0; Win64; x64），如果不提供则从 User-Agent 解析
        **kwargs: 其他传递给 launch_persistent_context 的参数

    Returns:
        BrowserContext: Firefox 浏览器上下文对象（持久化模式）

    Example:
        ```python
        from playwright.sync_api import sync_playwright
        from common.firefox import launch_persistent_context

        with sync_playwright() as playwright:
            context = launch_persistent_context(
                playwright,
                user_data_dir="./firefox_user_data",
                headless=False,
                locale="zh-CN",
                geolocation={"latitude": 39.9042, "longitude": 116.4074, "accuracy": 100}
            )
            page = context.new_page()
            page.goto("https://example.com")
            # 关闭后，数据会保存在 user_data_dir 中
        ```
    """
    # 默认权限
    if permissions is None:
        permissions = ["geolocation"]

    # 构建 User-Agent（根据 Firefox 版本和操作系统）
    if user_agent is None:
        # 默认 Firefox 版本
        if firefox_version is None:
            firefox_version = "121.0"

        # 默认操作系统平台
        if os_platform is None:
            os_platform = "Windows NT 10.0; Win64; x64"

        # 构建 Firefox User-Agent
        user_agent = (
            f"Mozilla/5.0 ({os_platform}; rv:{firefox_version}) "
            f"Gecko/20100101 Firefox/{firefox_version}"
        )

    # 准备上下文参数（持久化模式）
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

    # Firefox 启动参数
    launch_options = {
        "headless": headless,
        "slow_mo": slow_mo,
    }

    # 合并额外的启动参数
    launch_options.update(kwargs)

    # 启动持久化上下文
    context = playwright.firefox.launch_persistent_context(
        user_data_dir=user_data_dir,
        **launch_options,
        **context_options,
    )

    # 注入反检测脚本
    _inject_anti_detection_scripts(context)

    return context

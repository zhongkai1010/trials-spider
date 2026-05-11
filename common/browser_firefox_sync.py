"""基于 Mozilla Firefox 的浏览器操作工具模块 (Playwright 同步 API).

与 ``common.browser_sync`` 在上下文、init 脚本、stealth、请求头方面对齐;
``create_browser`` 使用 ``playwright.firefox.launch(...)``.
Firefox 无 Chromium CDP, ``create_browser_context`` 内 CDP 注入分支一般为空操作,
仍保留结构以便与 ``browser_sync`` / ``browser_edge_sync`` 一致.

init 脚本与硬件指纹仍来自 ``common.browser``; 调优说明见 ``tests/common/browser/creepjs.md``.
"""

# region 导入与依赖
from typing import Any, Dict, Tuple

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright_stealth import Stealth

from common.browser import (
    DEFAULT_PAGE_HEADERS,
    BrowserConfig,
    build_antidetect_cdp_evaluate_script,
    build_antidetect_init_script_from_config,
    chromium_network_user_agent_override_params,
    normalize_browser_hardware_fields,
)

# endregion

# region Stealth 实例（默认全关 evasion）
_stealth_sync = Stealth(
    chrome_app=False,
    chrome_csi=False,
    chrome_load_times=False,
    hairline=False,
    iframe_content_window=False,
    media_codecs=False,
    navigator_hardware_concurrency=False,
    navigator_languages=False,
    navigator_languages_override=None,  # type: ignore[arg-type]
    navigator_permissions=False,
    navigator_platform=False,
    navigator_platform_override=None,  # type: ignore[arg-type]
    navigator_plugins=False,
    navigator_user_agent=False,
    navigator_vendor=False,
    navigator_webdriver=False,
    error_prototype=False,
    sec_ch_ua=False,
    webgl_vendor=False,
    chrome_runtime=False,
)

# endregion

# region CDP 与会话内 Page 挂钩
def _attach_chromium_cdp_to_page(
    page: Page,
    context: BrowserContext,
    browser: Browser,
    browser_config: BrowserConfig,
) -> None:
    """Firefox 下 CDP 常不可用, 吞掉异常."""

    try:
        session = context.new_cdp_session(page)
        session.send(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": build_antidetect_cdp_evaluate_script(browser_config)},
        )
        if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":
            try:
                session.send(
                    "Network.setUserAgentOverride",
                    chromium_network_user_agent_override_params(browser_config),
                )
            except Exception:
                pass
    except Exception:
        pass


def _register_chromium_cdp_on_each_page(
    context: BrowserContext,
    browser: Browser,
    browser_config: BrowserConfig,
) -> None:
    """对后续 ``context.new_page()`` 注册的 Page 补充 CDP."""

    def _on_page(page: Page) -> None:
        _attach_chromium_cdp_to_page(page, context, browser, browser_config)

    context.on("page", _on_page)

# endregion

# region 对外 API
def create_browser(playwright: Playwright, browser_config: BrowserConfig) -> Browser:
    """使用 BrowserConfig 创建 Firefox 浏览器实例."""
    # 启动 Firefox（无 Chromium CDP；指纹以 init 脚本为主）
    return playwright.firefox.launch(
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
    )


def create_browser_context(
    browser: Browser,
    browser_config: BrowserConfig,
) -> BrowserContext:
    """基于 BrowserConfig 创建浏览器上下文 (隐私模式). 与 ``browser_sync`` 字段一致."""
    # 原地修正 hardwareConcurrency / deviceMemory 等，与 init 脚本占位一致
    normalize_browser_hardware_fields(browser_config)
    context_options: Dict[str, Any] = {
        "viewport": {"width": browser_config.viewport_width, "height": browser_config.viewport_height},
        "device_scale_factor": 1,
        "user_agent": browser_config.user_agent,
        "locale": browser_config.locale,
        "timezone_id": browser_config.timezone,
        "permissions": browser_config.permissions,
        "java_script_enabled": True,
        "accept_downloads": True,
        "ignore_https_errors": browser_config.ignore_https_errors,
    }
    if browser_config.geolocation is not None:
        context_options["geolocation"] = browser_config.geolocation

    context = browser.new_context(**context_options)
    setattr(context, "_trials_spider_browser_cfg", browser_config)
    # 应用 stealth（本模块实例已关闭各 evasion，与 browser.py 策略一致）
    _stealth_sync.apply_stealth_sync(context)
    # 后续 new_page 尝试挂 CDP（Firefox 下多为空操作，结构与 Chromium 模块对齐）
    _register_chromium_cdp_on_each_page(context, browser, browser_config)

    # 主文档 init：WebDriver 隐藏与 UA-CH、硬件等指纹脚本
    context.add_init_script(build_antidetect_init_script_from_config(browser_config))
    return context


def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面. stealth 已在 ``create_browser_context`` 绑定到 context."""
    page = context.new_page()
    br = context.browser
    cfg = getattr(context, "_trials_spider_browser_cfg", None)
    if br is not None and cfg is not None:
        # 尽早尝试 CDP 早期脚本（Firefox 常不可用，内部吞异常）
        _attach_chromium_cdp_to_page(page, context, br, cfg)
    # 文档请求头（Accept / Sec-Fetch-* 等）
    page.set_extra_http_headers(DEFAULT_PAGE_HEADERS)
    return page

# endregion

# region 模块导出（单核主键）
# __all__ 须为元组字面量且勿再经其它名间接赋值，basedpyright 才能解析导出名
__all__ = ("create_browser", "create_browser_context", "create_browser_page")
__PRIMARY_API__: Tuple[str, ...] = ("create_browser", "create_browser_context", "create_browser_page")
# endregion

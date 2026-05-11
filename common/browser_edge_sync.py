"""基于 Microsoft Edge 的浏览器操作工具模块 (Playwright 同步 API).

与 ``common.browser_sync`` 行为一致, 仅 ``create_browser`` 通过
``playwright.chromium.launch(channel='msedge', ...)`` 使用本机安装的 Edge (Chromium 内核),
其余上下文、stealth、请求头与 CDP 注入逻辑相同.

指纹与 Client Hints 见 ``common.browser``; 调优说明见 ``tests/common/browser/creepjs.md``.
"""

# region 导入与依赖
from typing import Any, Dict, Tuple

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright_stealth import Stealth

from common.browser import (
    CHROMIUM_EXTRA_LAUNCH_ARGS_FOR_FINGERPRINT,
    CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS,
    DEFAULT_PAGE_HEADERS,
    BrowserConfig,
    align_browser_config_to_chromium_engine,
    build_antidetect_cdp_evaluate_script,
    build_antidetect_init_script_from_config,
    chromium_client_hint_headers,
    chromium_network_user_agent_override_params,
    normalize_browser_hardware_fields,
    register_chromium_context_serviceworker_fingerprint_sync,
    wire_chromium_navigator_hardware_patch_listeners_sync,
    wire_chromium_page_dedicated_worker_fingerprint_sync,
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
    """对单个 Page 同步注册 CDP 早期脚本."""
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
        wire_chromium_navigator_hardware_patch_listeners_sync(page, browser, browser_config)
        wire_chromium_page_dedicated_worker_fingerprint_sync(page, browser_config)

    context.on("page", _on_page)

# endregion

# region 对外 API
def create_browser(playwright: Playwright, browser_config: BrowserConfig) -> Browser:
    """使用 BrowserConfig 创建 Microsoft Edge 浏览器实例."""
    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--no-sandbox",
        "--disable-setuid-sandbox",
        *CHROMIUM_EXTRA_LAUNCH_ARGS_FOR_FINGERPRINT,
    ]
    loc = (browser_config.locale or "").strip()
    if loc:
        launch_args.append(f"--lang={loc}")
    # 启动本机 Edge（Chromium channel=msedge，含指纹 launch 参数与去自动化默认项）
    browser = playwright.chromium.launch(
        channel="msedge",
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
        args=launch_args,
        ignore_default_args=list(CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS),
    )
    # 将 cfg 中 UA / browser_version 与当前 Playwright 内核主版本对齐
    align_browser_config_to_chromium_engine(browser, browser_config)
    return browser


def create_browser_context(
    browser: Browser,
    browser_config: BrowserConfig,
) -> BrowserContext:
    """基于 BrowserConfig 创建浏览器上下文 (隐私模式). 与 ``browser_sync`` 一致."""
    # 再次对齐 UA，避免 launch 后版本信息与 context 不一致
    align_browser_config_to_chromium_engine(browser, browser_config)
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
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":
        # 与 UA 一致的 Sec-CH-UA* 请求头，并允许 SW 以便指纹挂钩
        context_options["extra_http_headers"] = chromium_client_hint_headers(browser_config)
        context_options["service_workers"] = "allow"

    context = browser.new_context(**context_options)
    setattr(context, "_trials_spider_browser_cfg", browser_config)
    # 为 Chromium context 注册 Service Worker 相关指纹注入
    register_chromium_context_serviceworker_fingerprint_sync(context, browser, browser_config)
    # 应用 stealth（本模块实例已关闭各 evasion，与 browser.py 策略一致）
    _stealth_sync.apply_stealth_sync(context)
    # 后续 new_page 也挂上 CDP / navigator 补丁 / Worker 指纹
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
        # 首屏页尽早注入 CDP 早期脚本与 UA 元数据
        _attach_chromium_cdp_to_page(page, context, br, cfg)
        # 监听 navigation 以补硬件相关 navigator 补丁
        wire_chromium_navigator_hardware_patch_listeners_sync(page, br, cfg)
        # Dedicated Worker 创建时异步注入与主线程一致的指纹
        wire_chromium_page_dedicated_worker_fingerprint_sync(page, cfg)
    # 文档请求头（Accept / Sec-Fetch-* 等），与自动化默认略有差异
    page.set_extra_http_headers(DEFAULT_PAGE_HEADERS)
    return page

# endregion

# region 模块导出（单核主键）
# __all__ 须为元组字面量且勿再经其它名间接赋值，basedpyright 才能解析导出名
__all__ = ("create_browser", "create_browser_context", "create_browser_page")
__PRIMARY_API__: Tuple[str, ...] = ("create_browser", "create_browser_context", "create_browser_page")
# endregion

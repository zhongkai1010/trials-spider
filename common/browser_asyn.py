"""浏览器操作工具模块（异步）

基于 common.browser 的异步版本，使用 Playwright async_api。
对外入口见 ``__PRIMARY_API__`` / ``__all__``；CDP/init 脚本与请求头复用 common.browser 常量。
调优说明见 ``tests/common/browser/creepjs.md``（时区/语言与 IP 一致等）.
"""

# region 导入与依赖
import asyncio
from typing import Any, Dict, Tuple

from playwright.async_api import Browser, BrowserContext, Page, Playwright, Response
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
    register_chromium_context_serviceworker_fingerprint_async,
    wire_chromium_navigator_hardware_patch_listeners_async,
    wire_chromium_page_dedicated_worker_fingerprint_async,
)

# endregion

# region Stealth 实例（默认全关 evasion）
_stealth_async = Stealth(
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

# region CDP 与会话内 Page 挂钩（异步）
async def _attach_chromium_cdp_to_page_async(
    page: Page,
    context: BrowserContext,
    browser: Browser,
    browser_config: BrowserConfig,
) -> None:
    """对单个 Page 注册 CDP 早期脚本 (异步)."""
    try:
        session = await context.new_cdp_session(page)
        await session.send(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": build_antidetect_cdp_evaluate_script(browser_config)},
        )
        if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":
            try:
                await session.send(
                    "Network.setUserAgentOverride",
                    chromium_network_user_agent_override_params(browser_config),
                )
            except Exception:
                pass
    except Exception:
        pass


def _register_chromium_cdp_on_each_page_async(
    context: BrowserContext,
    browser: Browser,
    browser_config: BrowserConfig,
) -> None:
    """在每个新 Page 上注册 CDP (不经 ``create_browser_page`` 的路径)."""

    async def _on_page(page: Page) -> None:
        await _attach_chromium_cdp_to_page_async(page, context, browser, browser_config)
        await wire_chromium_navigator_hardware_patch_listeners_async(page, browser, browser_config)
        await wire_chromium_page_dedicated_worker_fingerprint_async(page, browser_config)

    def _schedule(page: Page) -> None:
        asyncio.create_task(_on_page(page))

    context.on("page", _schedule)

# endregion

# region 对外 API
async def create_browser(playwright: Playwright, browser_config: BrowserConfig) -> Browser:
    """创建浏览器实例（异步）。与参考文件 create_browser_async 一致。"""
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
    # 启动 Chromium（含指纹相关 launch 参数与去自动化默认项）
    browser = await playwright.chromium.launch(
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
        args=launch_args,
        ignore_default_args=list(CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS),
    )
    # 将 cfg 中 UA / browser_version 与当前 Playwright 内核主版本对齐
    align_browser_config_to_chromium_engine(browser, browser_config)
    return browser


async def create_browser_context(
    browser: Browser,
    browser_config: BrowserConfig,
) -> BrowserContext:
    """创建浏览器上下文（异步）。与参考文件 create_browser_context_async 一致，使用精简 CDP 避免空白页。"""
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
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":
        # 与 UA 一致的 Sec-CH-UA* 请求头，并允许 SW 以便指纹挂钩
        context_options["extra_http_headers"] = chromium_client_hint_headers(browser_config)
        context_options["service_workers"] = "allow"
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
    setattr(context, "_trials_spider_browser_cfg", browser_config)
    # 为 Chromium context 注册 Service Worker 相关指纹注入（异步）
    await register_chromium_context_serviceworker_fingerprint_async(context, browser, browser_config)
    # 应用 stealth（本模块实例已关闭各 evasion，与 browser.py 策略一致）
    await _stealth_async.apply_stealth_async(context)
    # 后续 new_page 也挂上 CDP / navigator 补丁 / Worker 指纹
    _register_chromium_cdp_on_each_page_async(context, browser, browser_config)

    # 主文档 init：WebDriver 隐藏与 UA-CH、硬件等指纹脚本
    await context.add_init_script(build_antidetect_init_script_from_config(browser_config))
    return context


async def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面（异步）。stealth 已在 ``create_browser_context`` 绑定到 context。"""
    page = await context.new_page()
    br = context.browser
    cfg = getattr(context, "_trials_spider_browser_cfg", None)
    if br is not None and cfg is not None:
        # 首屏页尽早注入 CDP 早期脚本与 UA 元数据
        await _attach_chromium_cdp_to_page_async(page, context, br, cfg)
        # 监听 navigation 以补硬件相关 navigator 补丁
        await wire_chromium_navigator_hardware_patch_listeners_async(page, br, cfg)
        # Dedicated Worker 创建时注入与主线程一致的指纹
        await wire_chromium_page_dedicated_worker_fingerprint_async(page, cfg)
    # 文档请求头（Accept / Sec-Fetch-* 等），与自动化默认略有差异
    await page.set_extra_http_headers(DEFAULT_PAGE_HEADERS)
    return page


async def create_context_and_goto(
    browser: Any,
    browser_config: BrowserConfig,
    url: str,
) -> Tuple[BrowserContext, Page, Response | None]:
    """从已有浏览器创建 Context 与 Page，打开 URL（异步）。返回 (context, page)。
    与参考文件一致：先 new_page 再 goto，使用 load 等待避免空白页。
    """
    # 创建上下文与首屏 Page（含 init/CDP/stealth 链）
    context = await create_browser_context(browser, browser_config)
    page = await create_browser_page(context)
    page_timeout = browser_config.page_timeout
    # 导航至目标 URL（networkidle，超时取 cfg.page_timeout）
    result = await page.goto(url, wait_until="networkidle", timeout=page_timeout)
    return context, page, result

# endregion

# region 模块导出（单核主键）
# __all__ 须为元组字面量且勿再经其它名间接赋值，basedpyright 才能解析导出名
__all__ = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "create_context_and_goto",
)
# 与 __all__ 内容一致的单核主键元组（独立字面量，避免 __all__ = __PRIMARY_API__ 等反向引用触发告警）
__PRIMARY_API__: Tuple[str, ...] = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "create_context_and_goto",
)
# endregion

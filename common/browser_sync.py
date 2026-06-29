"""浏览器操作工具模块

提供 Playwright 浏览器和页面的创建、管理等功能，包括浏览器上下文创建、
页面初始化、标签页管理等工具函数。
- URL 格式验证
- 页码验证
- 安全 URL 构建（防止 URL 注入）
- 浏览器资源管理（创建、验证、清理）
- 浏览器错误处理

指纹与 Client Hints 由 ``common.browser`` 经 CDP ``Network.setUserAgentOverride`` 与 init 脚本注入;
与 **rebrowser-patches** 配合时勿再叠 ``playwright-stealth`` (见 ``tests/common/browser/rebrowser-patches.md``).
调优与 CreepJS 测试报告见 ``tests/common/browser/creepjs.md`` (与 ``common.browser`` 中 WebGL/WebGPU/UA-CH 实现同步).
"""

# region 导入与依赖
import sys
import threading
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any, Optional

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from common.browser import (
    CHROMIUM_EXTRA_LAUNCH_ARGS_FOR_FINGERPRINT,
    CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS,
    DEFAULT_PAGE_HEADERS,
    BrowserConfig,
    align_browser_config_to_chromium_engine,
    build_antidetect_cdp_evaluate_script,
    build_antidetect_init_script_from_config,
    build_chromium_worker_scope_antidetect_evaluate_source,
    chromium_network_user_agent_override_params,
    normalize_browser_hardware_fields,
    register_chromium_context_serviceworker_fingerprint_sync,
    wire_chromium_navigator_hardware_patch_listeners_sync,
    wire_chromium_page_dedicated_worker_fingerprint_sync,
)

_PLAYWRIGHT_START_LOCK = threading.Lock()


@contextmanager
def managed_sync_playwright() -> Generator[Playwright, None, None]:
    """串行化 Playwright 驱动进程启停，避免 Windows 多线程同时 spawn 触发 WinError 32。

    仅锁定 ``sync_playwright`` 的 ``__enter__`` / ``__exit__``，不阻塞并发页面操作。
    """
    manager = sync_playwright()
    with _PLAYWRIGHT_START_LOCK:
        playwright = manager.__enter__()
    exc_info: tuple[type[BaseException] | None, BaseException | None, Any] = (None, None, None)
    try:
        yield playwright
    except BaseException:
        exc_info = sys.exc_info()
        raise
    finally:
        with _PLAYWRIGHT_START_LOCK:
            manager.__exit__(*exc_info)


def close_page_safely(page: Page | None) -> None:
    """安全关闭页面，避免导航未完成时 ``close`` 阻塞线程。

    ``page.goto`` 超时后 Playwright 可能仍在后台导航，此时普通 ``close()``
    会等待导航结束，导致多线程下载 worker 卡死。
    """
    if page is None:
        return
    try:
        page.close(run_before_unload=False)
    except Exception:
        pass


def close_browser(
    browser: Optional[Browser] = None,
    context: Optional[BrowserContext] = None,
) -> None:
    """安全关闭 context 和 browser，忽略异常。"""
    try:
        if context:
            context.close()
    except Exception:
        pass
    try:
        if browser:
            browser.close()
    except Exception:
        pass


def restart_browser(
    playwright: Playwright,
    browser_config: BrowserConfig,
    target_url: str,
    timeout_ms: int = 60000,
) -> tuple[Browser, BrowserContext, Page]:
    """创建新浏览器并打开 target_url，等待加载完成。

    Returns:
        (browser, context, page) 三元组
    """
    browser = create_browser(playwright, browser_config)
    context = create_browser_context(browser, browser_config)
    page = create_browser_page(context)
    page.set_default_timeout(timeout_ms)
    page.goto(target_url, timeout=timeout_ms)
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    return browser, context, page


# endregion


# region CDP 与会话内 Page 挂钩
def _attach_chromium_cdp_to_page(
    page: Page,
    context: BrowserContext,
    browser: "Browser",
    browser_config: BrowserConfig,
) -> None:
    """对单个 Page 同步注册 CDP 早期脚本 (避免仅依赖 ``context.on('page')`` 时序晚于首次脚本检测)."""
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
    browser: "Browser",
    browser_config: BrowserConfig,
) -> None:
    """对后续通过 ``context.new_page()`` 创建的 Page 注册 CDP (不经 ``create_browser_page`` 的路径)."""

    def _on_page(page: Page) -> None:
        _attach_chromium_cdp_to_page(page, context, browser, browser_config)
        wire_chromium_navigator_hardware_patch_listeners_sync(page, browser, browser_config)
        wire_chromium_page_dedicated_worker_fingerprint_sync(page, browser_config)

    context.on("page", _on_page)


# endregion


# region 对外 API
def create_browser(
    playwright: Playwright,
    browser_config: BrowserConfig,
    *,
    channel: Optional[str] = None,
) -> Browser:
    """使用 BrowserConfig 创建浏览器实例。

    Args:
        playwright: 已启动的同步 Playwright 实例。
        browser_config: 浏览器配置。
        channel: Chromium 渠道；为 ``None`` 时使用 Playwright 内置 Chromium，
            传 ``"msedge"`` / ``"chrome"`` 等可启动本机对应内核（替代旧
            ``browser_edge_sync.create_browser``）。

    Returns:
        已对齐 UA 的 Browser 实例。
    """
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
    launch_kwargs: dict[str, Any] = {
        "headless": browser_config.headless,
        "slow_mo": browser_config.slow_mo,
        "args": launch_args,
        "ignore_default_args": list(CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS),
    }
    if channel:
        launch_kwargs["channel"] = channel
    # 启动 Chromium（含指纹相关 launch 参数与去自动化默认项）
    browser = playwright.chromium.launch(**launch_kwargs)
    # 将 cfg 中 UA / browser_version 与当前 Playwright 内核主版本对齐
    align_browser_config_to_chromium_engine(browser, browser_config)
    return browser


def create_browser_context(
    browser: Browser,
    browser_config: BrowserConfig,
) -> BrowserContext:
    """基于 BrowserConfig 创建浏览器上下文（隐私模式）。"""
    # 再次对齐 UA，避免 launch 后版本信息与 context 不一致
    align_browser_config_to_chromium_engine(browser, browser_config)
    # 原地修正 hardwareConcurrency / deviceMemory 等，与 init 脚本占位一致
    normalize_browser_hardware_fields(browser_config)
    context_options: dict[str, Any] = {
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
        # Sec-CH-UA* 由 CDP userAgentMetadata 提供, 避免与 ``extra_http_headers`` 双轨不一致
        context_options["service_workers"] = "allow"

    context = browser.new_context(**context_options)
    setattr(context, "_trials_spider_browser_cfg", browser_config)
    # 为 Chromium context 注册 Service Worker 相关指纹注入
    register_chromium_context_serviceworker_fingerprint_sync(context, browser, browser_config)
    # 后续 new_page 也挂上 CDP / navigator 补丁 / Worker 指纹
    _register_chromium_cdp_on_each_page(context, browser, browser_config)

    # Worker 域 init：仅 Dedicated/Service/Shared Worker 执行，与主文档 UA-CH 等对齐（先于主文档 init）
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":
        context.add_init_script(build_chromium_worker_scope_antidetect_evaluate_source(browser_config))
    # 主文档 init：WebDriver 隐藏与 UA-CH、硬件等指纹脚本
    context.add_init_script(build_antidetect_init_script_from_config(browser_config))
    return context


def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面。"""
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
__all__ = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "close_page_safely",
    "close_browser",
    "managed_sync_playwright",
    "restart_browser",
)
__PRIMARY_API__: tuple[str, ...] = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "close_page_safely",
    "close_browser",
    "managed_sync_playwright",
    "restart_browser",
)
# endregion

"""浏览器操作工具模块（异步）

基于 common.browser_fingerprint 的异步版本，使用 Playwright async_api。
与 **rebrowser-patches** 配合时不使用 ``playwright-stealth`` (见 ``tests/common/browser/rebrowser-patches.md``).
指纹与 CreepJS 回归说明见 ``tests/common/browser/creepjs.md``
(含 WebGL vendor/renderer 与 WebGPU 对齐、``getParameter`` ``toString`` 等，均由 ``common.browser_fingerprint`` 生成).
"""

# region 导入与依赖
import asyncio
import weakref
from typing import Any

from playwright.async_api import Browser, BrowserContext, Page, Playwright, Response

from common.browser_config import (
    BrowserConfig,
    browser_context_headers,
    capped_networkidle_timeout_ms,
    normalized_geolocation_options,
)
from common.browser_constants import (
    CHROMIUM_EXTRA_LAUNCH_ARGS_FOR_FINGERPRINT,
    CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS,
)
from common.browser_fingerprint import (
    align_browser_config_to_chromium_engine,
    build_antidetect_cdp_evaluate_script,
    build_antidetect_init_script_from_config,
    build_chromium_worker_scope_antidetect_evaluate_source,
    chromium_network_user_agent_override_params,
    normalize_browser_hardware_fields,
    register_chromium_context_serviceworker_fingerprint_async,
    wire_chromium_navigator_hardware_patch_listeners_async,
    wire_chromium_page_dedicated_worker_fingerprint_async,
)
from common.browser_tasks import create_tracked_background_task

# Windows 上多 asyncio 协程同时 chromium.launch 时，偶发某一进程永久挂起且不打日志
# （cde_trial update 10 路并发已复现）。串行化 launch 仅略增启动耗时，换取可观测超时/异常。
# 须按 event loop 分别持锁：cde_trial 管道在同一进程内多次 asyncio.run() 串行跑多个 worker，
# 模块级单一 asyncio.Lock 会绑定已关闭的 loop，触发 "bound to a different event loop"。
_ASYNC_BROWSER_LAUNCH_LOCKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()

# endregion


# region 对外 API
async def create_browser(
    playwright: Playwright,
    browser_config: BrowserConfig,
    *,
    launch_timeout_ms: int | None = None,
) -> Browser:
    """创建浏览器实例（异步）。

    与 ``browser_sync.create_browser`` 对齐：支持 ``launch`` 超时，并在 Windows 上串行化
    ``chromium.launch``，避免多协程同时拉起进程时无声挂死。

    Args:
        playwright: 已启动的 Playwright 实例。
        browser_config: 浏览器配置。
        launch_timeout_ms: Chromium 进程启动超时（毫秒）；默认取 ``browser_config.page_timeout``。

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
    if loc:  # 配置语言存在时同步到 Chromium 启动参数
        launch_args.append(f"--lang={loc}")
    timeout_ms = launch_timeout_ms if launch_timeout_ms is not None else browser_config.page_timeout
    # Windows 下串行化 launch，避免多协程同时启动 Chromium 时挂死
    async with _get_async_browser_launch_lock():
        # 启动 Chromium（含指纹相关 launch 参数与去自动化默认项）
        browser = await playwright.chromium.launch(
            headless=browser_config.headless,
            slow_mo=browser_config.slow_mo,
            args=launch_args,
            ignore_default_args=list(CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS),
            timeout=max(1, timeout_ms),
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
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":  # Chromium 支持 Service Worker 指纹注入
        context_options["service_workers"] = "allow"
    geo_options = normalized_geolocation_options(browser_config.geolocation)
    if geo_options is not None:  # 坐标配置有效时才启用定位模拟
        context_options["geolocation"] = geo_options

    # 创建隔离上下文，承载本次异步采集任务的页面与 Worker
    context = await browser.new_context(**context_options)
    setattr(context, "_trials_spider_browser_cfg", browser_config)
    # 为 Chromium context 注册 Service Worker 相关指纹注入（异步）
    await register_chromium_context_serviceworker_fingerprint_async(context, browser, browser_config)
    # 后续 new_page 也挂上 CDP / navigator 补丁 / Worker 指纹
    _register_chromium_cdp_on_each_page_async(context, browser, browser_config)

    # Worker 域 init：仅 Worker 全局执行，与主线程指纹一致（先于主文档 init）
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":  # 仅 Chromium 注入 Worker 域补丁
        await context.add_init_script(build_chromium_worker_scope_antidetect_evaluate_source(browser_config))
    # 主文档 init：WebDriver 隐藏与 UA-CH、硬件等指纹脚本
    await context.add_init_script(build_antidetect_init_script_from_config(browser_config))
    return context


async def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面（异步）。

    从 context 挂载的 ``_trials_spider_browser_cfg`` 读取 ``page_timeout`` 并设为 Page 默认超时，
    使 ``evaluate`` / ``wait_for_load_state`` 等未显式传 timeout 的调用与 config.ini 一致，
    避免 Playwright 默认 30s 与业务配置脱节导致异步 worker 假死。
    """
    page = await context.new_page()
    br = context.browser
    cfg = getattr(context, "_trials_spider_browser_cfg", None)
    if br is not None and cfg is not None:  # 上下文携带配置时补齐首屏页面指纹挂钩
        # 首屏页尽早注入 CDP 早期脚本与 UA 元数据
        await _attach_chromium_cdp_to_page_async(page, context, br, cfg)
        # 监听 navigation 以补硬件相关 navigator 补丁
        await wire_chromium_navigator_hardware_patch_listeners_async(page, br, cfg)
        # Dedicated Worker 创建时注入与主线程一致的指纹
        await wire_chromium_page_dedicated_worker_fingerprint_async(page, cfg)
    if cfg is not None:  # 使用配置超时覆盖 Playwright 默认 30 秒
        page.set_default_timeout(cfg.page_timeout)
    # 文档请求头（Accept / Sec-Fetch-* 等），与自动化默认略有差异
    await page.set_extra_http_headers(browser_context_headers(cfg if cfg is not None else BrowserConfig()))
    return page


async def create_context_and_goto(
    browser: Any,
    browser_config: BrowserConfig,
    url: str,
) -> tuple[BrowserContext, Page, Response | None]:
    """从已有浏览器创建 Context 与 Page，打开 URL（异步）。返回 (context, page)。

    首屏导航与 ``browser_sync.restart_browser`` 对齐：``domcontentloaded`` 保证基本可用，
    ``networkidle`` 使用 capped 超时且失败不阻断，避免 CDE 等站点长连接导致协程无声阻塞。
    """
    # 创建上下文与首屏 Page（含 init/CDP 链）
    context = await create_browser_context(browser, browser_config)
    page = await create_browser_page(context)
    page_timeout = browser_config.page_timeout
    # networkidle 只等待上限时间，避免长连接站点阻塞异步任务
    networkidle_cap = capped_networkidle_timeout_ms(page_timeout)
    # 导航至目标 URL（domcontentloaded 优先，避免首屏 networkidle 长时间无法达成）
    result = await page.goto(url, wait_until="domcontentloaded", timeout=page_timeout)
    try:
        await page.wait_for_load_state("networkidle", timeout=networkidle_cap)
    except Exception:
        pass  # networkidle 超时后仍继续，由后续定位器/gotopage 校验页面可用性
    return context, page, result


async def close_browser(
    browser: Browser | None = None,
    context: BrowserContext | None = None,
    page: Page | None = None,
    *,
    close_timeout_sec: float = 10.0,
) -> None:
    """安全关闭 page、context 和 browser（异步），忽略异常。

    与 ``browser_sync.close_browser`` 对应，供 cde_trial 等异步 worker 复用，
    避免在各 worker 内重复实现 ``_close_browser``。

    Args:
        browser: 待关闭的 Browser，可为 None。
        context: 待关闭的 BrowserContext，可为 None。
        page: 待关闭的 Page，可为 None。
        close_timeout_sec: 单项关闭最长等待秒数。
    """
    try:
        if page:  # page 存在时优先关闭，打断可能仍在进行的导航
            await asyncio.wait_for(page.close(run_before_unload=False), timeout=close_timeout_sec)
    except Exception:
        pass
    try:
        if context:  # context 存在时释放隔离会话
            await asyncio.wait_for(context.close(), timeout=close_timeout_sec)
    except Exception:
        pass
    try:
        if browser:  # browser 存在时释放浏览器进程
            await asyncio.wait_for(browser.close(), timeout=close_timeout_sec)
    except Exception:
        pass


# endregion


# region 私有辅助：launch 锁与 CDP 挂钩（异步）
def _get_async_browser_launch_lock() -> asyncio.Lock:
    """返回当前运行中 event loop 专属的 launch 锁。

    每次 ``asyncio.run()`` 会新建 loop；loop 回收后 WeakKeyDictionary 自动丢弃对应锁，
    避免跨 worker 复用已失效的 ``asyncio.Lock``。
    """
    # 以当前运行中的 event loop 作为锁的生命周期边界
    loop = asyncio.get_running_loop()
    lock = _ASYNC_BROWSER_LAUNCH_LOCKS.get(loop)
    if lock is None:  # 当前 loop 首次启动浏览器时创建专属锁
        lock = asyncio.Lock()
        _ASYNC_BROWSER_LAUNCH_LOCKS[loop] = lock
    return lock


async def _attach_chromium_cdp_to_page_async(
    page: Page,
    context: BrowserContext,
    browser: Browser,
    browser_config: BrowserConfig,
) -> None:
    """对单个 Page 注册 CDP 早期脚本 (异步)."""
    try:
        # 为当前页面创建 CDP 会话，确保脚本早于页面业务脚本执行
        session = await context.new_cdp_session(page)
        # 注册页面新文档早期脚本，补齐 UA / UA-CH / 硬件 / GPU
        await session.send(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": build_antidetect_cdp_evaluate_script(browser_config)},
        )
        if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":  # Chromium 支持 CDP UA 元数据覆盖
            try:
                # 使用 CDP 覆盖 UA 与 userAgentMetadata，避免 Client Hints 漂移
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
        # 对绕过 create_browser_page 的页面补上 CDP 早期脚本
        await _attach_chromium_cdp_to_page_async(page, context, browser, browser_config)
        # 导航后补硬件字段，避免 Chromium 生命周期内写回默认值
        await wire_chromium_navigator_hardware_patch_listeners_async(page, browser, browser_config)
        # Dedicated Worker 创建时注入与主线程一致的指纹
        await wire_chromium_page_dedicated_worker_fingerprint_async(page, browser_config)

    def _schedule(page: Page) -> None:
        # Playwright 事件回调是同步入口，这里转为后台异步任务执行
        create_tracked_background_task(_on_page(page), "browser_asyn.context.page")

    # 监听 context 级页面创建，覆盖调用方自行 new_page 的路径
    context.on("page", _schedule)


# endregion

# region 模块导出（单核主键）
# __all__ 须为元组字面量且勿再经其它名间接赋值，basedpyright 才能解析导出名
__all__ = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "create_context_and_goto",
    "close_browser",
)
# 与 __all__ 内容一致的单核主键元组（独立字面量，避免 __all__ = __PRIMARY_API__ 等反向引用触发告警）
__PRIMARY_API__: tuple[str, ...] = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "create_context_and_goto",
    "close_browser",
)
# endregion

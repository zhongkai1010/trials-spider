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
import time
from collections.abc import Callable, Generator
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
    # 驱动进程启动阶段串行化，规避 Windows 文件占用冲突
    with _PLAYWRIGHT_START_LOCK:
        playwright = manager.__enter__()
    exc_info: tuple[type[BaseException] | None, BaseException | None, Any] = (None, None, None)
    try:
        yield playwright
    except BaseException:
        # 保留业务异常信息，交给 Playwright manager 正确退出
        exc_info = sys.exc_info()
        raise
    finally:
        # 驱动退出同样串行化，避免多线程同时清理驱动文件
        with _PLAYWRIGHT_START_LOCK:
            manager.__exit__(*exc_info)


@contextmanager
def managed_sync_playwright_with_retry(
    *,
    max_retries: int = 3,
    retry_interval_sec: float = 0.5,
) -> Generator[Playwright, None, None]:
    """``managed_sync_playwright`` 的 WinError 32 重试封装。

    Windows 上多线程几乎同时进入 ``sync_playwright`` 时，偶发驱动文件被占用；
    短暂退避后重试可提高成功率。仅对 WinError 32 重试，其它异常原样抛出。

    Args:
        max_retries: 失败后额外重试次数（总尝试 ``max_retries + 1`` 次）。
        retry_interval_sec: 首次重试前等待秒数，逐次线性递增。
    """
    last_exc: BaseException | None = None
    for attempt in range(max_retries + 1):  # 按配置次数重试 Playwright 驱动启动
        try:
            # 每次尝试都复用串行化入口，避免绕过锁保护
            with managed_sync_playwright() as playwright:
                yield playwright
                return
        except (PermissionError, OSError) as exc:
            if not _is_playwright_driver_winerror_32(exc):  # 非驱动文件占用问题不吞异常
                raise
            last_exc = exc
            if attempt >= max_retries:  # 已达最大重试次数时保留原异常
                raise
            # 线性退避，给 Playwright 驱动文件释放时间
            time.sleep(retry_interval_sec * (attempt + 1))
    if last_exc is not None:  # 理论兜底，确保静态分析理解异常出口
        raise last_exc


def close_page_safely(page: Page | None) -> None:
    """安全关闭页面，避免导航未完成时 ``close`` 阻塞线程。

    ``page.goto`` 超时后 Playwright 可能仍在后台导航，此时普通 ``close()``
    会等待导航结束，导致多线程下载 worker 卡死。
    """
    if page is None:  # 没有页面对象时无需释放
        return
    try:
        # 跳过 beforeunload，避免页面脚本阻塞关闭
        page.close(run_before_unload=False)
    except Exception:
        pass


def close_browser(
    browser: Optional[Browser] = None,
    context: Optional[BrowserContext] = None,
    page: Optional[Page] = None,
) -> None:
    """安全关闭 page、context 和 browser，忽略异常。"""
    # 先关闭 page，优先打断可能仍在进行的导航
    close_page_safely(page)
    try:
        if context:  # context 存在时释放隔离会话
            context.close()
    except Exception:
        pass
    try:
        if browser:  # browser 存在时释放浏览器进程
            browser.close()
    except Exception:
        pass


@contextmanager
def playwright_step_guard(
    timeout_sec: float,
    on_timeout: Callable[[], None],
    label: str,
) -> Generator[None, None, None]:
    """Playwright 同步步骤 watchdog：超时后强制关闭资源以打断假死。

    Playwright Sync API 必须在同一线程调用，无法用线程池包一层超时；
    因此在独立 Timer 中触发 ``on_timeout``（通常关 browser/page），
    使阻塞中的 Playwright 调用尽快失败，再由外层捕获并重启浏览器。

    Args:
        timeout_sec: 步骤最长允许秒数。
        on_timeout: 超时回调，应关闭当前 browser/context/page。
        label: 步骤描述，用于 ``TimeoutError`` 文案。

    Raises:
        TimeoutError: 步骤执行超过 ``timeout_sec``。
    """
    fired = {"value": False}

    def _fire() -> None:
        fired["value"] = True
        try:
            # 超时后主动关闭当前资源，促使阻塞中的同步 API 返回
            on_timeout()
        except Exception:
            pass

    # 独立计时器负责超时打断，不包裹业务线程本身
    timer = threading.Timer(timeout_sec, _fire)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        # 正常完成时取消计时器，避免后续误触发关闭
        timer.cancel()
    if fired["value"]:  # 计时器已触发时向外层报告本步骤超时
        raise TimeoutError(f"{label} 超过 {timeout_sec:.0f}s 未完成")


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
    # 创建浏览器进程，并使用本次重启传入的启动超时
    browser = create_browser(playwright, browser_config, launch_timeout_ms=timeout_ms)
    # 创建隔离上下文，注入指纹脚本与权限配置
    context = create_browser_context(browser, browser_config)
    # 创建首页并补齐 CDP / Worker 监听
    page = create_browser_page(context)
    page.set_default_timeout(timeout_ms)
    # 首屏只等待 DOM 可用，避免长连接页面卡死在 networkidle
    page.goto(target_url, timeout=timeout_ms, wait_until="domcontentloaded")
    # networkidle 易受长连接影响导致长时间阻塞，失败时不阻断后续操作
    try:
        page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 30_000))
    except Exception:
        pass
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
        # 为当前页面创建 CDP 会话，确保脚本早于页面业务脚本执行
        session = context.new_cdp_session(page)
        # 注册页面新文档早期脚本，补齐 UA / UA-CH / 硬件 / GPU
        session.send(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": build_antidetect_cdp_evaluate_script(browser_config)},
        )
        if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":  # Chromium 支持 CDP UA 元数据覆盖
            try:
                # 使用 CDP 覆盖 UA 与 userAgentMetadata，避免 Client Hints 漂移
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
        # 对绕过 create_browser_page 的页面补上 CDP 早期脚本
        _attach_chromium_cdp_to_page(page, context, browser, browser_config)
        # 导航后补硬件字段，避免 Chromium 生命周期内写回默认值
        wire_chromium_navigator_hardware_patch_listeners_sync(page, browser, browser_config)
        # Dedicated Worker 创建时同步注入 Worker 域指纹
        wire_chromium_page_dedicated_worker_fingerprint_sync(page, browser_config)

    # 监听 context 级页面创建，覆盖调用方自行 new_page 的路径
    context.on("page", _on_page)


def _is_playwright_driver_winerror_32(exc: BaseException) -> bool:
    """判断是否为 Windows 上多线程同时启动 Playwright 驱动时的文件占用错误。"""
    if isinstance(exc, PermissionError):  # 仅权限/文件占用类错误需要按 WinError 32 重试
        winerror = getattr(exc, "winerror", None)
        if winerror == 32:  # 标准 Windows 文件占用错误码
            return True
        if "WinError 32" in str(exc) or "另一个程序正在使用此文件" in str(exc):  # 兼容异常文本携带错误码
            return True
    return False


# endregion


# region 对外 API
def create_browser(
    playwright: Playwright,
    browser_config: BrowserConfig,
    *,
    channel: Optional[str] = None,
    launch_timeout_ms: int = 60_000,
) -> Browser:
    """使用 BrowserConfig 创建浏览器实例。

    Args:
        playwright: 已启动的同步 Playwright 实例。
        browser_config: 浏览器配置。
        channel: Chromium 渠道；为 ``None`` 时使用 Playwright 内置 Chromium，
            传 ``"msedge"`` / ``"chrome"`` 等可启动本机对应内核（替代旧
            ``browser_edge_sync.create_browser``）。
        launch_timeout_ms: Chromium 进程启动超时（毫秒）。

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
    launch_kwargs: dict[str, Any] = {
        "headless": browser_config.headless,
        "slow_mo": browser_config.slow_mo,
        "args": launch_args,
        "ignore_default_args": list(CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS),
    }
    if channel:  # 指定本机浏览器渠道时切换到对应 Chromium 内核
        launch_kwargs["channel"] = channel
    launch_kwargs["timeout"] = max(1, launch_timeout_ms)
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
    if browser_config.geolocation is not None:  # 配置坐标时开启浏览器定位模拟
        context_options["geolocation"] = browser_config.geolocation
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":  # Chromium 支持 Service Worker 指纹注入
        # Sec-CH-UA* 由 CDP userAgentMetadata 提供, 避免与 ``extra_http_headers`` 双轨不一致
        context_options["service_workers"] = "allow"

    # 创建隔离上下文，承载本次采集任务的页面与 Worker
    context = browser.new_context(**context_options)
    setattr(context, "_trials_spider_browser_cfg", browser_config)
    # 为 Chromium context 注册 Service Worker 相关指纹注入
    register_chromium_context_serviceworker_fingerprint_sync(context, browser, browser_config)
    # 后续 new_page 也挂上 CDP / navigator 补丁 / Worker 指纹
    _register_chromium_cdp_on_each_page(context, browser, browser_config)

    # Worker 域 init：仅 Dedicated/Service/Shared Worker 执行，与主文档 UA-CH 等对齐（先于主文档 init）
    if getattr(getattr(browser, "browser_type", None), "name", "") == "chromium":  # 仅 Chromium 注入 Worker 域补丁
        context.add_init_script(build_chromium_worker_scope_antidetect_evaluate_source(browser_config))
    # 主文档 init：WebDriver 隐藏与 UA-CH、硬件等指纹脚本
    context.add_init_script(build_antidetect_init_script_from_config(browser_config))
    return context


def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面。

    从 context 挂载的 ``_trials_spider_browser_cfg`` 读取 ``page_timeout`` 并设为 Page 默认超时，
    与 ``browser_asyn.create_browser_page`` 行为一致，避免未显式传 timeout 的 Playwright 调用假死。
    """
    page = context.new_page()
    br = context.browser
    cfg = getattr(context, "_trials_spider_browser_cfg", None)
    if br is not None and cfg is not None:  # 上下文携带配置时补齐首屏页面指纹挂钩
        # 首屏页尽早注入 CDP 早期脚本与 UA 元数据
        _attach_chromium_cdp_to_page(page, context, br, cfg)
        # 监听 navigation 以补硬件相关 navigator 补丁
        wire_chromium_navigator_hardware_patch_listeners_sync(page, br, cfg)
        # Dedicated Worker 创建时异步注入与主线程一致的指纹
        wire_chromium_page_dedicated_worker_fingerprint_sync(page, cfg)
    if cfg is not None:  # 使用配置超时覆盖 Playwright 默认 30 秒
        page.set_default_timeout(cfg.page_timeout)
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
    "managed_sync_playwright_with_retry",
    "playwright_step_guard",
    "restart_browser",
)
__PRIMARY_API__: tuple[str, ...] = (
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "close_page_safely",
    "close_browser",
    "managed_sync_playwright",
    "managed_sync_playwright_with_retry",
    "playwright_step_guard",
    "restart_browser",
)
# endregion

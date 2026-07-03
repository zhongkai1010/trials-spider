from __future__ import annotations

# 与 common.browser 中 create_browser_context 的 add_init_script 一致
# region 导入与依赖
import asyncio
import json
import re
from configparser import ConfigParser
from dataclasses import dataclass, field
from typing import Any

from common.constants import (
    BROWSER_DEVICE_MEMORY_GB,
    BROWSER_GEOLOCATION,
    BROWSER_HARDWARE_CONCURRENCY,
    BROWSER_HEADLESS,
    BROWSER_IGNORE_HTTPS_ERRORS,
    BROWSER_LOCALE,
    BROWSER_OS_PLATFORM,
    BROWSER_PAGE_TIMEOUT,
    BROWSER_PERMISSIONS,
    BROWSER_SECTION,
    BROWSER_SLOW_MO,
    BROWSER_STEP_TIMEOUT,
    BROWSER_TIMEZONE,
    BROWSER_USER_AGENT,
    BROWSER_VERSION,
    BROWSER_VIEWPORT_HEIGHT,
    BROWSER_VIEWPORT_WIDTH,
)
from common.log import Logger

# endregion


# region CDP 早期脚本 build_antidetect_cdp_evaluate_script
def build_antidetect_cdp_evaluate_script(cfg: BrowserConfig) -> str:
    """供 CDP ``Page.addScriptToEvaluateOnNewDocument``, 在页面最早阶段覆盖 UA / UA-CH / 硬件 / GPU.

    使用 **rebrowser-patches** 时 CDP 层 ``webdriver`` / ``Runtime.enable`` 等已由补丁处理
    (见 ``tests/common/browser/rebrowser-patches.md``), 此处不再重复注入静态 webdriver 片段,
    仅保留早于 init 的 UA / ``userAgentData`` / 硬件 / WebGPU 等与 ``BrowserConfig`` 一致的内容.
    """
    normalize_browser_hardware_fields(cfg)
    major = _chrome_major_from_config(cfg)
    if not major.isdigit():
        major = "120"
    try:
        cores = cfg.hardware_concurrency
    except (TypeError, ValueError):
        cores = 8
    cores = max(1, min(256, cores))
    try:
        mem = cfg.device_memory_gb
    except (TypeError, ValueError):
        mem = 8
    mem = max(2, min(64, mem))
    plat = _ua_ch_platform_from_config(cfg)
    plat_ver = _ua_ch_platform_version_from_config(cfg)
    full_ver = _chrome_ua_ch_full_version_from_config(cfg)
    nav_ua = json.dumps(_effective_user_agent(cfg))
    major_s = json.dumps(major)
    full_s = json.dumps(full_ver)
    plat_s = json.dumps(plat)
    plat_ver_s = json.dumps(plat_ver)
    grease_brand_s = json.dumps(UA_CH_GREASE_BRAND)
    grease_major_s = json.dumps(UA_CH_GREASE_VERSION_MAJOR)
    grease_full_s = json.dumps(UA_CH_GREASE_VERSION_FULL)
    gpu_vendor_s, gpu_device_s = _webgpu_mock_adapter_vendor_device_json(cfg)

    early = """
(function() {
    try {
        Object.defineProperty(navigator, 'userAgent', {
            get: function() { return __NAV_UA__; },
            configurable: true
        });
    } catch (e0) {}
    var brandsStatic = [
        { brand: 'Google Chrome', version: __MAJOR_S__ },
        { brand: 'Chromium', version: __MAJOR_S__ },
        { brand: __GREASE_BRAND_S__, version: __GREASE_MAJOR_S__ }
    ];
    var fullBrandList = [
        { brand: 'Google Chrome', version: __FULL_S__ },
        { brand: 'Chromium', version: __FULL_S__ },
        { brand: __GREASE_BRAND_S__, version: __GREASE_FULL_S__ }
    ];
    try {
        Object.defineProperty(navigator, 'userAgentData', {
            configurable: true,
            get: function() {
                return {
                    brands: brandsStatic,
                    mobile: false,
                    platform: __PLAT_S__,
                    getHighEntropyValues: function(hints) {
                        var full = {
                            architecture: 'x86',
                            bitness: '64',
                            brands: brandsStatic,
                            fullVersionList: fullBrandList,
                            formFactors: ['Desktop'],
                            model: '',
                            platform: __PLAT_S__,
                            platformVersion: __PLAT_VER_S__,
                            uaFullVersion: __FULL_S__,
                            fullVersion: __FULL_S__,
                            wow64: false
                        };
                        if (!hints || typeof hints[Symbol.iterator] !== 'function') {
                            return Promise.resolve(full);
                        }
                        var arr = [];
                        try {
                            for (var it = hints[Symbol.iterator](), st; !(st = it.next()).done; ) {
                                arr.push(st.value);
                            }
                        } catch (eh) {
                            return Promise.resolve(full);
                        }
                        if (arr.length === 0) {
                            return Promise.resolve(full);
                        }
                        var out = {};
                        for (var i = 0; i < arr.length; i++) {
                            var k = arr[i];
                            if (Object.prototype.hasOwnProperty.call(full, k)) {
                                out[k] = full[k];
                            }
                        }
                        return Promise.resolve(out);
                    },
                    toJSON: function() {
                        return { brands: brandsStatic, mobile: false, platform: __PLAT_S__ };
                    }
                };
            }
        });
    } catch (e1) {}
    try {
        Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
            get: function() { return __CORES__; },
            configurable: true
        });
    } catch (e2) {}
    try {
        Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
            get: function() { return __MEM__; },
            configurable: true
        });
    } catch (e3) {}
    setTimeout(function() {
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
                get: function() { return __CORES__; },
                configurable: true
            });
        } catch (s1) {}
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
                get: function() { return __MEM__; },
                configurable: true
            });
        } catch (s2) {}
    }, 0);
    function trialsSpiderPatchHwAfterBlink() {
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
                get: function() { return __CORES__; },
                configurable: true
            });
        } catch (h1) {}
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
                get: function() { return __MEM__; },
                configurable: true
            });
        } catch (h2) {}
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', trialsSpiderPatchHwAfterBlink);
    } else {
        trialsSpiderPatchHwAfterBlink();
    }
    try {
        if (typeof window.GPU === 'undefined') {
            window.GPU = function GPU() {};
        }
        try { delete Navigator.prototype.gpu; } catch (d0) {}
        try { delete navigator.gpu; } catch (dg) {}
        var lim = { maxTextureDimension2D: 8192, maxTextureDimension1D: 8192, maxBindGroups: 4 };
        var feat = new Set(['depth-clip-control', 'texture-compression-bc']);
        var ad = {
            isFallbackAdapter: false,
            features: feat,
            limits: lim,
            requestAdapterInfo: function() {
                return Promise.resolve({
                    vendor: __WEBGPU_VENDOR__,
                    architecture: 'x86_64',
                    device: __WEBGPU_DEVICE__,
                    description: ''
                });
            },
            requestDevice: function() {
                return Promise.resolve({
                    features: new Set(),
                    limits: lim,
                    lost: new Promise(function() {}),
                    queue: { submit: function() {}, onSubmittedWorkDone: function() { return Promise.resolve(); } },
                    destroy: function() {}
                });
            }
        };
        var gpuIface = {
            wgslLanguageFeatures: new Set(['readonly_and_readwrite_storage_textures']),
            getPreferredCanvasFormat: function() { return 'bgra8unorm'; },
            requestAdapter: function() { return Promise.resolve(ad); }
        };
        Object.defineProperty(Navigator.prototype, 'gpu', {
            configurable: true,
            get: function() { return gpuIface; }
        });
    } catch (e4) {}
})();
"""
    early = (
        early.replace("__NAV_UA__", nav_ua)
        .replace("__MAJOR_S__", major_s)
        .replace("__FULL_S__", full_s)
        .replace("__PLAT_S__", plat_s)
        .replace("__PLAT_VER_S__", plat_ver_s)
        .replace("__GREASE_BRAND_S__", grease_brand_s)
        .replace("__GREASE_MAJOR_S__", grease_major_s)
        .replace("__GREASE_FULL_S__", grease_full_s)
        .replace("__WEBGPU_VENDOR__", gpu_vendor_s)
        .replace("__WEBGPU_DEVICE__", gpu_device_s)
        .replace("__CORES__", str(cores))
        .replace("__MEM__", str(mem))
    )
    return early


# endregion

# region Chromium 启动参数与默认 HTTP 请求头
# Playwright 默认会带 ``--enable-automation``, 促使 ``navigator.webdriver === true`` 等自动化标记;
# 从默认启动参数中排除后, 再结合 init/CDP 脚本, 更易使 CreepJS ``webDriverIsOn`` 等为 false (仍受 CDP 管道等影响).
CHROMIUM_IGNORE_DEFAULT_LAUNCH_ARGS: tuple[str, ...] = ("--enable-automation",)

# rebrowser-patches 下宜保持启动参数极简 (与 ``tests/common/browser/rebrowser-patches.md`` 示例一致);
# 各模块仍传 ``--disable-blink-features=AutomationControlled`` 等; 若需 WebGPU/站点隔离请自行扩展.
CHROMIUM_EXTRA_LAUNCH_ARGS_FOR_FINGERPRINT: tuple[str, ...] = ()

# Client Hints GREASE 第三项 (与 ``tests/common/browser/rebrowser-patches.md`` 中 ``userAgentData.brands`` 一致)
UA_CH_GREASE_BRAND = "Not-A.Brand"
UA_CH_GREASE_VERSION_MAJOR = "99"
UA_CH_GREASE_VERSION_FULL = "99.0.0.0"

DEFAULT_PAGE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "max-age=0",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-User": "?1",
}

# endregion


# region BrowserConfig 数据类
@dataclass
class BrowserConfig:
    """浏览器配置.

    指纹相关说明见 ``tests/common/browser/creepjs.md`` 与 ``tests/common/browser/rebrowser-patches.md``;
    若需模拟 Windows 11 的 Client Hints ``platformVersion=15``, 请在 ``os_platform`` 中显式包含
    ``windows 11`` 或 ``win11`` (默认 ``Windows NT 10.0; Win64; x64`` 对应 ``platformVersion`` 为 10.x).
    Chromium 下 ``align_browser_config_to_chromium_engine`` 会将 ``browser_version`` 与引擎主版本对齐为
    ``主版本.0.0.0``; Client Hints / ``userAgentData`` 全版本串亦用该形式, 避免高熵构建号 (见 creepjs.md).
    WebGL ``UNMASKED_VENDOR_WEBGL`` / ``UNMASKED_RENDERER_WEBGL`` 与 WebGPU 桩、Worker 域脚本由
    ``common.browser`` 统一生成.
    """

    """是否无头模式运行浏览器"""
    headless: bool = True

    """浏览器慢速模式延迟（毫秒）"""
    slow_mo: int = 500

    """页面超时时间（毫秒）"""
    page_timeout: int = 60000

    """Playwright 单步 watchdog 超时（秒），超时强制关浏览器并触发重启"""
    step_timeout_sec: int = 300

    """视口宽度（像素）"""
    viewport_width: int = 1920

    """视口高度（像素）"""
    viewport_height: int = 1080

    """语言环境"""
    locale: str = "zh-CN"

    """时区"""
    timezone: str = "Asia/Shanghai"

    """权限"""
    permissions: list[str] = field(default_factory=lambda: ["geolocation"])

    """操作系统平台"""
    os_platform: str = "Windows NT 10.0; Win64; x64"

    """浏览器版本"""
    browser_version: str = "120.0.0.0"

    """用户代理（默认与 os_platform / browser_version 默认值一致）"""
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    """逻辑 CPU 数, 与 device_memory_gb 搭配宜合理 (如 8 核 + 8GB)"""
    hardware_concurrency: int = 8

    """Chrome navigator.deviceMemory 档位 (GB 整数, 常见 8)"""
    device_memory_gb: int = 8

    """地理位置信息"""
    geolocation: dict[str, Any] | None = None

    """是否忽略 HTTPS 证书错误（如证书过期、日期无效），仅在对端证书不可信时使用"""
    ignore_https_errors: bool = False


def capped_networkidle_timeout_ms(page_timeout: int, cap_ms: int = 30_000) -> int:
    """将 ``networkidle`` 等待超时限制在 cap_ms 内。

    部分站点（如 CDE 临床试验公示）存在长连接或轮询，``networkidle`` 可能长时间无法满足；
    与 ``browser_sync.restart_browser`` 中 ``min(timeout_ms, 30_000)`` 策略一致，
    供 ``browser_asyn``、``cde_trial`` 等异步路径复用，避免 worker 无声阻塞。

    Args:
        page_timeout: 配置中的页面超时（毫秒）。
        cap_ms: ``networkidle`` 上限，默认 30 秒。

    Returns:
        ``min(page_timeout, cap_ms)``，至少 1 毫秒。
    """
    # 将业务超时和 networkidle 上限折中，避免长连接页面拖死 Worker
    return min(max(1, page_timeout), cap_ms)


# endregion


# region UA / Chrome 主版本 / 内存与核数辅助函数
def _effective_user_agent(cfg: BrowserConfig) -> str:
    """返回非空 UA: 优先 cfg.user_agent, 否则按 browser_version 拼 Chrome UA."""
    ua = (cfg.user_agent or "").strip()
    if ua:  # 调用方显式配置 UA 时优先尊重配置
        return ua
    bv = (cfg.browser_version or "120.0.0.0").strip()
    return f"Mozilla/5.0 ({cfg.os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{bv} Safari/537.36"


def _chrome_major_from_user_agent(ua: str) -> str:
    """从 UA 字符串解析 Chrome 主版本, 无则返回空串."""
    m = re.search(r"Chrome/(\d+)", (ua or "").strip(), re.IGNORECASE)
    return m.group(1) if m else ""


def _chrome_major_from_config(cfg: BrowserConfig) -> str:
    """从有效 UA 或 browser_version 解析 Chrome 主版本号 (数字字符串)。"""
    m = _chrome_major_from_user_agent(_effective_user_agent(cfg))
    if m:  # UA 中存在 Chrome 主版本时以 UA 为准
        return m
    parts = (cfg.browser_version or "120.0.0.0").strip().split(".")
    if parts and parts[0].isdigit():  # browser_version 首段可用时作为兜底主版本
        return parts[0]
    return "120"


def _chrome_full_version_from_config(cfg: BrowserConfig) -> str:
    """Chrome 四段完整版本, 优先 ``browser_version``, 次从 UA 的 ``Chrome/w.x.y.z`` 解析, 否则 ``major.0.0.0``."""
    bv = (cfg.browser_version or "").strip()
    if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", bv):  # browser_version 已是四段版本时直接复用
        return bv
    ua = _effective_user_agent(cfg)
    m = re.search(r"Chrome/(\d+\.\d+\.\d+\.\d+)", ua, re.IGNORECASE)
    if m:  # UA 携带完整 Chrome 版本时作为次优来源
        return m.group(1)
    major = _chrome_major_from_config(cfg)
    return f"{major}.0.0.0"


def _chrome_ua_ch_full_version_from_config(cfg: BrowserConfig) -> str:
    """Client Hints / ``userAgentData`` 用的四段版本: 恒为 ``主版本.0.0.0``, 避免构建号废话被 CreepJS 标红."""
    return f"{_chrome_major_from_config(cfg)}.0.0.0"


def _cfg_implies_windows_11(cfg: BrowserConfig) -> bool:
    """是否按配置模拟 Windows 11 (用于 platformVersion 与 GPU 桩档位)."""
    o = (cfg.os_platform or "").lower()
    return "windows 11" in o or "win11" in o


def _coherent_device_memory_gb(cores: int, mem: int) -> int:
    """拉高 deviceMemory 下限, 避免高核数配过低内存 (如 20 核 + 8GB)."""
    cores = max(1, min(256, cores))
    mem = max(2, min(64, mem))
    if cores >= 24:  # 高核心数机器通常需要更高内存画像
        floor = 32
    elif cores >= 20:  # 20 核同样按工作站级别内存处理
        floor = 32
    elif cores >= 16:  # 16 核画像至少匹配 16GB 内存
        floor = 16
    elif cores >= 12:  # 12 核画像避免落到 8GB 低配组合
        floor = 16
    elif cores >= 8:  # 常见桌面 8 核对应 8GB 起步
        floor = 8
    else:  # 低核心数保留基础 4GB 画像
        floor = 4
    return max(mem, floor)


def _plausible_core_cap_for_memory_gb(mem_gb: int) -> int:
    """按常见整机配置限制逻辑核上限, 避免「多核 + 低内存」组合 (Cloudflare 等会直接判假)."""
    mem_gb = max(2, min(64, mem_gb))
    if mem_gb <= 4:  # 低内存设备限制为低核心画像
        return 4
    if mem_gb <= 8:  # 8GB 内存通常不超过 8 逻辑核
        return 8
    if mem_gb <= 16:  # 16GB 内存对应主流中高配桌面
        return 16
    if mem_gb <= 32:  # 32GB 内存允许更高核心数但仍收敛
        return 24
    return 32


# endregion


# region 硬件归一、主线程/Worker 指纹与 Service Worker 挂钩
def normalize_browser_hardware_fields(cfg: BrowserConfig) -> None:
    """原地修正 CPU / 内存档位, 使配置自洽 (与脚本内 HW 占位一致).

    先按声明内存限制核数, 再按核数抬高内存下限, 最后再按新内存收紧核数.
    """
    try:
        c = cfg.hardware_concurrency
    except (TypeError, ValueError):
        c = 8
    try:
        m = cfg.device_memory_gb
    except (TypeError, ValueError):
        m = 8
    # 先把异常配置压回浏览器可接受范围
    c = max(1, min(256, c))
    m = max(2, min(64, m))
    # 按内存限制核心数，避免低内存高核心的异常组合
    c = min(c, _plausible_core_cap_for_memory_gb(m))
    # 按核心数抬高内存下限，使硬件画像更接近真实设备
    m = _coherent_device_memory_gb(c, m)
    # 内存被抬高后再收紧一次核心数，保持双向一致
    c = min(c, _plausible_core_cap_for_memory_gb(m))
    cfg.hardware_concurrency = c
    cfg.device_memory_gb = m


def _browser_type_name_is_chromium(browser: Any) -> bool:
    """判断 Playwright Browser 是否为 Chromium 内核。"""
    return getattr(getattr(browser, "browser_type", None), "name", "") == "chromium"


def build_chromium_navigator_hardware_patch_evaluate_source(cfg: BrowserConfig) -> str:
    """生成可在主世界 ``page.evaluate`` 执行的硬件补丁脚本.

    Chromium 可能在文档生命周期内再次写回 ``Navigator.prototype.hardwareConcurrency``;
    CDP / init 阶段对原型链的修改不一定持久, 故在每次 ``domcontentloaded`` 后由 Playwright 再执行一次.

    Args:
        cfg: 浏览器配置; 本函数会原地 ``normalize_browser_hardware_fields``.

    Returns:
        无参数、立即执行的 IIFE 源码字符串.
    """
    # 先归一硬件字段，确保生成脚本中的 CPU / 内存值自洽
    normalize_browser_hardware_fields(cfg)
    try:
        cores = cfg.hardware_concurrency
    except (TypeError, ValueError):
        cores = 8
    cores = max(1, min(256, cores))
    try:
        mem = cfg.device_memory_gb
    except (TypeError, ValueError):
        mem = 8
    mem = max(2, min(64, mem))
    return f"""(() => {{
  const _cores = {cores};
  const _mem = {mem};
  const np = Object.getPrototypeOf(navigator);
  try {{
    Object.defineProperty(np, "hardwareConcurrency", {{ get: () => _cores, configurable: true }});
  }} catch (e0) {{}}
  try {{
    Object.defineProperty(np, "deviceMemory", {{ get: () => _mem, configurable: true }});
  }} catch (e1) {{}}
}})();"""


def wire_chromium_navigator_hardware_patch_listeners_sync(
    page: Any,
    browser: Any,
    browser_config: BrowserConfig,
) -> None:
    """Chromium 系: 注册 ``domcontentloaded`` 后同步 ``evaluate`` 硬件补丁, 并立即对当前文档执行一次.

    Args:
        page: Playwright 同步 ``Page``.
        browser: 所属 ``Browser``; 非 chromium 时不注册.
        browser_config: 与上下文一致的 ``BrowserConfig``.
    """
    if not _browser_type_name_is_chromium(browser):  # 非 Chromium 不支持该补丁路径
        return
    if getattr(page, "_trials_spider_hw_patch_wired", False):  # 同一页面只注册一次监听
        return
    setattr(page, "_trials_spider_hw_patch_wired", True)
    # 生成与当前上下文配置一致的硬件补丁脚本
    js = build_chromium_navigator_hardware_patch_evaluate_source(browser_config)

    def _patch_hw(_: Any = None) -> None:
        try:
            # 每次 DOM 可用后补写硬件字段，抵消 Chromium 生命周期内的默认值回写
            page.evaluate(js)
        except Exception:
            pass

    # 导航后再次执行，覆盖 SPA / 重载页面场景
    page.on("domcontentloaded", _patch_hw)
    # 当前文档立即执行一次，覆盖已打开页面
    _patch_hw()


async def wire_chromium_navigator_hardware_patch_listeners_async(
    page: Any,
    browser: Any,
    browser_config: BrowserConfig,
) -> None:
    """Chromium 系: 异步 API 下与 ``wire_chromium_navigator_hardware_patch_listeners_sync`` 等价."""
    if not _browser_type_name_is_chromium(browser):  # 非 Chromium 不支持该补丁路径
        return
    if getattr(page, "_trials_spider_hw_patch_wired", False):  # 同一页面只注册一次监听
        return
    setattr(page, "_trials_spider_hw_patch_wired", True)
    # 生成与当前上下文配置一致的硬件补丁脚本
    js = build_chromium_navigator_hardware_patch_evaluate_source(browser_config)

    async def _patch_hw(_: Any = None) -> None:
        try:
            # 每次 DOM 可用后补写硬件字段，抵消 Chromium 生命周期内的默认值回写
            await page.evaluate(js)
        except Exception:
            pass

    # 导航后再次执行，覆盖 SPA / 重载页面场景
    page.on("domcontentloaded", _patch_hw)
    # 当前文档立即执行一次，覆盖已打开页面
    await _patch_hw()


def build_chromium_worker_scope_antidetect_evaluate_source(cfg: BrowserConfig) -> str:
    """生成在 Dedicated Worker / Service Worker 内 ``evaluate`` 的补丁脚本.

    无 ``window`` / ``document``, 仅 ``globalThis`` + ``navigator``, 与主文档 UA / UA-CH / 硬件 / WebGPU 桩对齐.
    **rebrowser-patches** 已处理 Worker 内 ``webdriver`` 等协议层特征 (见 ``rebrowser-patches.md``),
    此处不再重复改 ``navigator.webdriver``, 仅统一 ``userAgent`` / ``userAgentData`` 等与主线程一致.

    Args:
        cfg: 浏览器配置; 会原地 ``normalize_browser_hardware_fields``.

    Returns:
        立即执行的 IIFE 源码 (无外层引号).
    """
    normalize_browser_hardware_fields(cfg)
    major = _chrome_major_from_config(cfg)
    if not major.isdigit():
        major = "120"
    try:
        cores = cfg.hardware_concurrency
    except (TypeError, ValueError):
        cores = 8
    cores = max(1, min(256, cores))
    try:
        mem = cfg.device_memory_gb
    except (TypeError, ValueError):
        mem = 8
    mem = max(2, min(64, mem))
    plat = _ua_ch_platform_from_config(cfg)
    plat_ver_s = json.dumps(_ua_ch_platform_version_from_config(cfg))
    full_ver = _chrome_ua_ch_full_version_from_config(cfg)
    nav_ua = json.dumps(_effective_user_agent(cfg))
    major_s = json.dumps(major)
    full_s = json.dumps(full_ver)
    plat_s = json.dumps(plat)
    grease_brand_s = json.dumps(UA_CH_GREASE_BRAND)
    grease_major_s = json.dumps(UA_CH_GREASE_VERSION_MAJOR)
    grease_full_s = json.dumps(UA_CH_GREASE_VERSION_FULL)
    gpu_vendor_s, gpu_device_s = _webgpu_mock_adapter_vendor_device_json(cfg)
    webgl_vendor_s = _webgl_unmasked_vendor_json(cfg)
    webgl_renderer_s = _webgl_unmasked_renderer_json(cfg)
    body = r"""
(function() {
    var inDedicated = typeof DedicatedWorkerGlobalScope !== 'undefined'
        && typeof self !== 'undefined' && self instanceof DedicatedWorkerGlobalScope;
    var inService = typeof ServiceWorkerGlobalScope !== 'undefined'
        && typeof self !== 'undefined' && self instanceof ServiceWorkerGlobalScope;
    var inShared = typeof SharedWorkerGlobalScope !== 'undefined'
        && typeof self !== 'undefined' && self instanceof SharedWorkerGlobalScope;
    if (!inDedicated && !inService && !inShared) { return; }
    var root = typeof globalThis !== 'undefined' ? globalThis : (typeof self !== 'undefined' ? self : this);
    if (!root.navigator) { return; }
    try {
        Object.defineProperty(root.navigator, 'userAgent', {
            get: function() { return __NAV_UA__; },
            configurable: true
        });
    } catch (w2) {}
    var brandsStatic = [
        { brand: 'Google Chrome', version: __MAJOR_S__ },
        { brand: 'Chromium', version: __MAJOR_S__ },
        { brand: __GREASE_BRAND_S__, version: __GREASE_MAJOR_S__ }
    ];
    var fullBrandList = [
        { brand: 'Google Chrome', version: __FULL_S__ },
        { brand: 'Chromium', version: __FULL_S__ },
        { brand: __GREASE_BRAND_S__, version: __GREASE_FULL_S__ }
    ];
    try {
        Object.defineProperty(root.navigator, 'userAgentData', {
            configurable: true,
            get: function() {
                return {
                    brands: brandsStatic,
                    mobile: false,
                    platform: __PLAT_S__,
                    getHighEntropyValues: function(hints) {
                        var full = {
                            architecture: 'x86',
                            bitness: '64',
                            brands: brandsStatic,
                            fullVersionList: fullBrandList,
                            formFactors: ['Desktop'],
                            model: '',
                            platform: __PLAT_S__,
                            platformVersion: __PLAT_VER_S__,
                            uaFullVersion: __FULL_S__,
                            fullVersion: __FULL_S__,
                            wow64: false
                        };
                        if (!hints || typeof hints[Symbol.iterator] !== 'function') {
                            return Promise.resolve(full);
                        }
                        var arr = [];
                        try {
                            for (var it = hints[Symbol.iterator](), st; !(st = it.next()).done; ) {
                                arr.push(st.value);
                            }
                        } catch (eh) {
                            return Promise.resolve(full);
                        }
                        if (arr.length === 0) {
                            return Promise.resolve(full);
                        }
                        var out = {};
                        for (var i = 0; i < arr.length; i++) {
                            var k = arr[i];
                            if (Object.prototype.hasOwnProperty.call(full, k)) {
                                out[k] = full[k];
                            }
                        }
                        return Promise.resolve(out);
                    },
                    toJSON: function() {
                        return { brands: brandsStatic, mobile: false, platform: __PLAT_S__ };
                    }
                };
            }
        });
    } catch (w3) {}
    try {
        if (typeof WebGLRenderingContext !== 'undefined' && WebGLRenderingContext.prototype) {
            var _wsVen = __WEBGL_VENDOR__;
            var _wsRen = __WEBGL_RENDERER__;
            var _wsOrig = WebGLRenderingContext.prototype.getParameter;
            function _wsGp1(p) {
                if (p === 37445) { return _wsVen; }
                if (p === 37446) { return _wsRen; }
                return _wsOrig.apply(this, arguments);
            }
            _wsGp1.toString = function() { return 'function getParameter() { [native code] }'; };
            WebGLRenderingContext.prototype.getParameter = _wsGp1;
            if (typeof WebGL2RenderingContext !== 'undefined' && WebGL2RenderingContext.prototype) {
                var _wsOrig2 = WebGL2RenderingContext.prototype.getParameter;
                function _wsGp2(p) {
                    if (p === 37445) { return _wsVen; }
                    if (p === 37446) { return _wsRen; }
                    return _wsOrig2.apply(this, arguments);
                }
                _wsGp2.toString = function() { return 'function getParameter() { [native code] }'; };
                WebGL2RenderingContext.prototype.getParameter = _wsGp2;
            }
        }
    } catch (wg) {}
    try {
        Object.defineProperty(Object.getPrototypeOf(root.navigator), 'hardwareConcurrency', {
            get: function() { return __CORES__; },
            configurable: true
        });
    } catch (w4) {}
    try {
        Object.defineProperty(Object.getPrototypeOf(root.navigator), 'deviceMemory', {
            get: function() { return __MEM__; },
            configurable: true
        });
    } catch (w5) {}
    setTimeout(function() {
        try {
            Object.defineProperty(Object.getPrototypeOf(root.navigator), 'hardwareConcurrency', {
                get: function() { return __CORES__; },
                configurable: true
            });
        } catch (t1) {}
        try {
            Object.defineProperty(Object.getPrototypeOf(root.navigator), 'deviceMemory', {
                get: function() { return __MEM__; },
                configurable: true
            });
        } catch (t2) {}
    }, 0);
    try {
        if (typeof root.GPU === 'undefined') {
            root.GPU = function GPU() {};
        }
        try { delete Navigator.prototype.gpu; } catch (d1) {}
        try { delete root.navigator.gpu; } catch (dg) {}
        var lim = { maxTextureDimension2D: 8192, maxTextureDimension1D: 8192, maxBindGroups: 4 };
        var feat = new Set(['depth-clip-control', 'texture-compression-bc']);
        var ad = {
            isFallbackAdapter: false,
            features: feat,
            limits: lim,
            requestAdapterInfo: function() {
                return Promise.resolve({
                    vendor: __WEBGPU_VENDOR__,
                    architecture: 'x86_64',
                    device: __WEBGPU_DEVICE__,
                    description: ''
                });
            },
            requestDevice: function() {
                return Promise.resolve({
                    features: new Set(),
                    limits: lim,
                    lost: new Promise(function() {}),
                    queue: { submit: function() {}, onSubmittedWorkDone: function() { return Promise.resolve(); } },
                    destroy: function() {}
                });
            }
        };
        var gpuIface = {
            wgslLanguageFeatures: new Set(['readonly_and_readwrite_storage_textures']),
            getPreferredCanvasFormat: function() { return 'bgra8unorm'; },
            requestAdapter: function() { return Promise.resolve(ad); }
        };
        Object.defineProperty(Navigator.prototype, 'gpu', {
            configurable: true,
            get: function() { return gpuIface; }
        });
    } catch (w6) {}
    try {
        if (typeof root.chrome === 'undefined') {
            root.chrome = {
                runtime: {},
                loadTimes: function() { return {}; },
                csi: function() { return {}; },
                app: {}
            };
        }
    } catch (w7) {}
})();
"""
    return (
        body.replace("__NAV_UA__", nav_ua)
        .replace("__MAJOR_S__", major_s)
        .replace("__FULL_S__", full_s)
        .replace("__PLAT_S__", plat_s)
        .replace("__PLAT_VER_S__", plat_ver_s)
        .replace("__GREASE_BRAND_S__", grease_brand_s)
        .replace("__GREASE_MAJOR_S__", grease_major_s)
        .replace("__GREASE_FULL_S__", grease_full_s)
        .replace("__WEBGPU_VENDOR__", gpu_vendor_s)
        .replace("__WEBGPU_DEVICE__", gpu_device_s)
        .replace("__WEBGL_VENDOR__", webgl_vendor_s)
        .replace("__WEBGL_RENDERER__", webgl_renderer_s)
        .replace("__CORES__", str(cores))
        .replace("__MEM__", str(mem))
    )


def inject_chromium_worker_fingerprint_sync(worker: Any, browser_config: BrowserConfig) -> None:
    """在 Playwright Worker 对象上执行 Worker 域指纹补丁 (同步 API).

    Args:
        worker: ``playwright.sync_api.Worker``.
        browser_config: 与主上下文一致的配置.
    """
    try:
        # 生成 Worker 域脚本，保证 Worker 内 UA / UA-CH 与主页面一致
        src = build_chromium_worker_scope_antidetect_evaluate_source(browser_config)
        # 同步 Worker 对象可直接 evaluate 注入
        worker.evaluate(src)
    except Exception:
        pass


async def inject_chromium_worker_fingerprint_async(worker: Any, browser_config: BrowserConfig) -> None:
    """异步 API 下与 ``inject_chromium_worker_fingerprint_sync`` 等价."""
    try:
        # 生成 Worker 域脚本，保证 Worker 内 UA / UA-CH 与主页面一致
        src = build_chromium_worker_scope_antidetect_evaluate_source(browser_config)
        # 异步 Worker 对象需要 await evaluate 完成注入
        await worker.evaluate(src)
    except Exception:
        pass


def register_chromium_context_serviceworker_fingerprint_sync(
    context: Any,
    browser: Any,
    browser_config: BrowserConfig,
) -> None:
    """Chromium: 为 Service Worker 注册指纹注入, 并尝试处理已存在的 ``context.service_workers``."""
    if not _browser_type_name_is_chromium(browser):  # 非 Chromium 无需注册 Service Worker 指纹补丁
        return
    if getattr(context, "_trials_spider_sw_fingerprint_registered", False):  # 同一上下文只注册一次监听
        return
    setattr(context, "_trials_spider_sw_fingerprint_registered", True)

    def _on_sw(worker: Any) -> None:
        # Service Worker 创建后立即补齐 Worker 域指纹
        inject_chromium_worker_fingerprint_sync(worker, browser_config)

    # 监听后续 Service Worker 创建事件
    context.on("serviceworker", _on_sw)
    try:
        for w in context.service_workers:  # 对注册监听前已存在的 Service Worker 进行补注入
            _on_sw(w)
    except Exception:
        pass


def wire_chromium_page_dedicated_worker_fingerprint_sync(page: Any, browser_config: BrowserConfig) -> None:
    """Chromium: 为页面后续创建的 Dedicated Worker 注册指纹注入."""
    if getattr(page, "_trials_spider_dedicated_worker_wired", False):  # 同一页面只注册一次 Worker 监听
        return
    setattr(page, "_trials_spider_dedicated_worker_wired", True)

    def _on_worker(worker: Any) -> None:
        # Dedicated Worker 创建后立即补齐 Worker 域指纹
        inject_chromium_worker_fingerprint_sync(worker, browser_config)

    # 监听页面级 Dedicated Worker 创建事件
    page.on("worker", _on_worker)


async def register_chromium_context_serviceworker_fingerprint_async(
    context: Any,
    browser: Any,
    browser_config: BrowserConfig,
) -> None:
    """异步 API 下注册 Service Worker 指纹注入."""
    if not _browser_type_name_is_chromium(browser):  # 非 Chromium 无需注册 Service Worker 指纹补丁
        return
    if getattr(context, "_trials_spider_sw_fingerprint_registered", False):  # 同一上下文只注册一次监听
        return
    setattr(context, "_trials_spider_sw_fingerprint_registered", True)

    async def _on_sw(worker: Any) -> None:
        # Service Worker 创建后立即补齐 Worker 域指纹
        await inject_chromium_worker_fingerprint_async(worker, browser_config)

    def _schedule_sw(worker: Any) -> None:
        # Playwright 事件回调是同步入口，这里转为后台异步任务执行
        asyncio.create_task(_on_sw(worker))

    # 监听后续 Service Worker 创建事件
    context.on("serviceworker", _schedule_sw)
    try:
        for w in context.service_workers:  # 对注册监听前已存在的 Service Worker 进行补注入
            await _on_sw(w)
    except Exception:
        pass


async def wire_chromium_page_dedicated_worker_fingerprint_async(page: Any, browser_config: BrowserConfig) -> None:
    """异步 API 下为 Dedicated Worker 注册指纹注入."""
    if getattr(page, "_trials_spider_dedicated_worker_wired", False):  # 同一页面只注册一次 Worker 监听
        return
    setattr(page, "_trials_spider_dedicated_worker_wired", True)

    async def _on_worker(worker: Any) -> None:
        # Dedicated Worker 创建后立即补齐 Worker 域指纹
        await inject_chromium_worker_fingerprint_async(worker, browser_config)

    def _schedule(worker: Any) -> None:
        # Playwright 事件回调是同步入口，这里转为后台异步任务执行
        asyncio.create_task(_on_worker(worker))

    # 监听页面级 Dedicated Worker 创建事件
    page.on("worker", _schedule)


# endregion


# region Chromium UA 对齐与 Client Hints / UA-CH
def align_browser_config_to_chromium_engine(browser: Any, cfg: BrowserConfig) -> None:
    """Chromium 内核下将 cfg 的 UA / browser_version 与 Playwright 自带内核主版本对齐.

    解决 config 写 Chrome/120 而引擎为 145 时, navigator 与 userAgentData 分裂的问题.
    非 chromium (如 firefox) 不修改.
    """
    bt = getattr(getattr(browser, "browser_type", None), "name", "") or ""
    if bt != "chromium":  # 非 Chromium 不需要对齐 Chrome UA
        return
    raw = (getattr(browser, "version", None) or "").strip()
    if not raw:  # 取不到内核版本时保持调用方配置
        return
    m = re.match(r"^(\d+)", raw)
    pw_major = m.group(1) if m else ""
    if not pw_major.isdigit():  # 主版本无法解析时保持调用方配置
        return
    cur = _chrome_major_from_config(cfg)
    desired_bv = f"{pw_major}.0.0.0"
    if cur == pw_major and (cfg.browser_version or "").strip() == desired_bv:  # 已经对齐时避免重复写入
        return
    # 将 UA 与 browser_version 统一到 Playwright 当前 Chromium 主版本
    cfg.browser_version = desired_bv
    cfg.user_agent = f"Mozilla/5.0 ({cfg.os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{cfg.browser_version} Safari/537.36"


def chromium_network_user_agent_override_params(cfg: BrowserConfig) -> dict[str, Any]:
    """供 CDP ``Network.setUserAgentOverride`` 的参数 (camelCase 与 CDP JSON 一致)."""
    # 组装 CDP 需要的 UA 与 userAgentMetadata，保持 Client Hints 一致
    ua = _effective_user_agent(cfg)
    major = _chrome_major_from_config(cfg)
    full_ver = _chrome_ua_ch_full_version_from_config(cfg)
    grease_full = UA_CH_GREASE_VERSION_FULL
    plat = _ua_ch_platform_from_config(cfg)
    meta: dict[str, Any] = {
        "brands": [
            {"brand": "Google Chrome", "version": major},
            {"brand": "Chromium", "version": major},
            {"brand": UA_CH_GREASE_BRAND, "version": UA_CH_GREASE_VERSION_MAJOR},
        ],
        "fullVersionList": [
            {"brand": "Google Chrome", "version": full_ver},
            {"brand": "Chromium", "version": full_ver},
            {"brand": UA_CH_GREASE_BRAND, "version": grease_full},
        ],
        "fullVersion": full_ver,
        "platform": plat,
        "platformVersion": _ua_ch_platform_version_from_config(cfg),
        "architecture": "x86",
        "model": "",
        "mobile": False,
        "bitness": "64",
        "wow64": False,
    }
    return {"userAgent": ua, "userAgentMetadata": meta}


def chromium_client_hint_headers(cfg: BrowserConfig) -> dict[str, str]:
    """与 UA / CDP 元数据一致的 Sec-CH-UA* 请求头 (顺序与 ``rebrowser-patches.md`` 中 ``userAgentData.brands`` 一致).

    若上下文已通过 ``Network.setUserAgentOverride`` 注入元数据, 可不再传本字典, 以免与 CDP 双轨漂移.
    """
    # 按当前配置生成与 CDP 元数据一致的 Sec-CH-UA 请求头
    major = _chrome_major_from_config(cfg)
    full_ver = _chrome_ua_ch_full_version_from_config(cfg)
    grease_full = UA_CH_GREASE_VERSION_FULL
    grease_maj = UA_CH_GREASE_VERSION_MAJOR
    gb = UA_CH_GREASE_BRAND
    plat = _ua_ch_platform_from_config(cfg)
    plat_hdr = json.dumps(plat)
    pv = _ua_ch_platform_version_from_config(cfg)
    pv_hdr = json.dumps(pv)
    sec_ch_ua = f'"Google Chrome";v="{major}", "Chromium";v="{major}", "{gb}";v="{grease_maj}"'
    sec_ch_ua_full = f'"Google Chrome";v="{full_ver}", "Chromium";v="{full_ver}", "{gb}";v="{grease_full}"'
    return {
        "Sec-CH-UA": sec_ch_ua,
        "Sec-CH-UA-Mobile": "?0",
        "Sec-CH-UA-Platform": plat_hdr,
        "Sec-CH-UA-Platform-Version": pv_hdr,
        "Sec-CH-UA-Full-Version-List": sec_ch_ua_full,
    }


def _ua_ch_platform_from_config(cfg: BrowserConfig) -> str:
    """userAgentData.platform 用简短平台名."""
    o = (cfg.os_platform or "").lower()
    if "mac" in o:  # macOS UA 映射为 Client Hints 平台名
        return "macOS"
    if "linux" in o:  # Linux UA 映射为 Client Hints 平台名
        return "Linux"
    return "Windows"


def _ua_ch_platform_version_from_config(cfg: BrowserConfig) -> str:
    """Client Hints / userAgentData.platformVersion, 与 UA 中 Windows 代际线索一致.

    仅返回内核式单值 (如 ``10.0.0`` / ``15.0.0``), 不含发行代号或 ``|`` 范围串, 以免被判定为指纹库占位符.
    缓解 CreepJS 等将「UA 含 Windows NT 10.0」与「platformVersion=15 (Win11)」判为伪造的红标;
    仅在 os_platform 显式含 Win11 线索时使用 15.x, 否则对 Windows 使用 10.x.
    """
    o = (cfg.os_platform or "").lower()
    if "mac" in o or "darwin" in o:  # macOS 使用稳定的 Darwin 版本画像
        return "14.5.0"
    if "linux" in o:  # Linux 使用内核版本画像
        return "6.5.0"
    if "windows 11" in o or "win11" in o:  # 显式 Win11 才使用 15.x
        return "15.0.0"
    if "windows" in o or "win64" in o or "win32" in o:  # 默认 Windows NT 10.x 画像
        return "10.0.0"
    return "10.0.0"


def _webgpu_mock_adapter_vendor_device_json(cfg: BrowserConfig) -> tuple[str, str]:
    """WebGPU ``requestAdapterInfo`` 桩的 vendor / device JSON 字面量, 与 UA-CH 平台常见 ANGLE 画像对齐.

    缓解 CreepJS 等将 WebGL 实机渲染器与 WebGPU 桩里 SwiftShader 文案交叉比对判假的问题.
    """
    plat = _ua_ch_platform_from_config(cfg)
    if plat == "Windows":  # Windows 画像使用 Intel ANGLE 文案
        vendor = "Google Inc. (Intel)"
        if _cfg_implies_windows_11(cfg):  # Win11 默认使用 Iris Xe 画像
            device = "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0)"
        else:
            device = "ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)"
    elif plat == "macOS":  # macOS 画像使用 Apple GPU / Metal
        vendor = "Google Inc. (Apple)"
        device = "ANGLE (Apple, Apple GPU, Metal 3)"
    else:  # Linux 画像保留 Chromium 常见 SwiftShader 文案
        vendor = "Google Inc. (Google)"
        device = "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)"
    return json.dumps(vendor), json.dumps(device)


def _webgl_unmasked_vendor_json(cfg: BrowserConfig) -> str:
    """WebGL ``UNMASKED_VENDOR_WEBGL`` (37445) 的 JSON 字面量, 与 WebGPU ``requestAdapterInfo().vendor`` 一致.

    Args:
        cfg: 浏览器配置, 用于按 UA-CH 平台选择供应商文案.

    Returns:
        已 ``json.dumps`` 的字符串, 可直接嵌入 Worker / init 脚本占位符.
    """
    plat = _ua_ch_platform_from_config(cfg)
    if plat == "Windows":  # Windows 画像使用 Intel 供应商文案
        s = "Google Inc. (Intel)"
    elif plat == "macOS":  # macOS 画像使用 Apple 供应商文案
        s = "Google Inc. (Apple)"
    else:  # Linux 画像使用 Google / SwiftShader 供应商文案
        s = "Google Inc. (Google)"
    return json.dumps(s)


def _webgl_unmasked_renderer_json(cfg: BrowserConfig) -> str:
    """WebGL ``UNMASKED_RENDERER_WEBGL`` (37446) 的 JSON 字面量.

    与 ``_webgpu_mock_adapter_vendor_device_json`` 中 Windows/macOS 的 device 文案一致,
    避免 vendor/renderer 与 WebGPU 交叉比对失败; 字符串不含 PCI 设备 ID.

    Args:
        cfg: 浏览器配置; ``os_platform`` 含 win11 线索时走 Iris Xe 画像, 否则 Windows 走 UHD 630.

    Returns:
        已 ``json.dumps`` 的渲染器名称, 供 init / Worker 脚本占位符替换.
    """
    plat = _ua_ch_platform_from_config(cfg)
    if plat == "Windows":  # Windows 画像使用 Intel ANGLE 渲染器
        if _cfg_implies_windows_11(cfg):  # Win11 默认使用 Iris Xe 画像
            s = "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0)"
        else:
            s = "ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)"
    elif plat == "macOS":  # macOS 画像使用 Apple GPU / Metal
        s = "ANGLE (Apple, Apple GPU, Metal 3)"
    else:  # Linux 画像保留 Chromium 常见 SwiftShader 文案
        s = "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)"
    return json.dumps(s)


# endregion


# region Init 指纹脚本与 ANTIDETECT_INIT_SCRIPT
def build_antidetect_init_script_from_config(cfg: BrowserConfig) -> str:
    """生成页面 init 脚本: WebDriver 隐藏 + 指纹补强 (plugins, UA-CH, 硬件, dnt/gpc, WebGPU 占位).

    Args:
        cfg: 浏览器配置, 用于对齐 Chrome 主版本与 hardwareConcurrency/deviceMemory.

    Returns:
        可传给 Playwright ``add_init_script`` 的完整 JS 源码字符串.
    """
    normalize_browser_hardware_fields(cfg)
    major = _chrome_major_from_config(cfg)
    if not major.isdigit():
        major = "120"
    try:
        cores = cfg.hardware_concurrency
    except (TypeError, ValueError):
        cores = 8
    cores = max(1, min(256, cores))
    try:
        mem = cfg.device_memory_gb
    except (TypeError, ValueError):
        mem = 8
    mem = max(2, min(64, mem))
    plat = _ua_ch_platform_from_config(cfg)
    full_ver = _chrome_ua_ch_full_version_from_config(cfg)
    nav_ua_js = json.dumps(_effective_user_agent(cfg))

    major_js = json.dumps(major)
    full_ver_js = json.dumps(full_ver)
    plat_js = json.dumps(plat)
    plat_ver_js = json.dumps(_ua_ch_platform_version_from_config(cfg))
    grease_brand_js = json.dumps(UA_CH_GREASE_BRAND)
    grease_major_js = json.dumps(UA_CH_GREASE_VERSION_MAJOR)
    grease_full_js = json.dumps(UA_CH_GREASE_VERSION_FULL)
    gpu_vendor_js, gpu_device_js = _webgpu_mock_adapter_vendor_device_json(cfg)
    webgl_vendor_js = _webgl_unmasked_vendor_json(cfg)
    webgl_renderer_js = _webgl_unmasked_renderer_json(cfg)

    # 占位符仅由本函数替换, 避免 f-string 与 JS 花括号冲突
    fingerprint = (
        r"""
// ---------- 指纹补强 (plugins / UA-CH / 硬件 / DNT / WebGPU) ----------
(function() {
    try {
        Object.defineProperty(navigator, 'userAgent', {
            get: function() { return __NAV_USER_AGENT__; },
            configurable: true
        });
    } catch (uaLock) {}
    const CHROME_MAJOR = __CHROME_MAJOR__;
    const UA_FULL_VERSION = __UA_FULL_VERSION__;
    const UACH_PLATFORM = __UACH_PLATFORM__;
    const HW_CORES = __HW_CORES__;
    const HW_MEM = __HW_MEM__;

    function buildPluginMimeSurface() {
        const pluginsData = [
            { name: 'PDF Viewer', filename: 'internal-pdf-viewer', description: 'Portable Document Format',
              mimeTypes: [{ type: 'application/pdf', description: 'Portable Document Format', suffixes: 'pdf' }] },
            { name: 'Chrome PDF Plugin', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai',
              description: 'Portable Document Format',
              mimeTypes: [{ type: 'application/pdf', description: '', suffixes: 'pdf' }] },
            { name: 'Chromium PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai',
              description: '',
              mimeTypes: [{ type: 'application/pdf', description: '', suffixes: 'pdf' }] },
            { name: 'Native Client', filename: 'internal-nacl-plugin', description: '',
              mimeTypes: [
                { type: 'application/x-nacl', description: 'Native Client module', suffixes: '' },
                { type: 'application/x-pnacl', description: 'Portable Native Client executable', suffixes: '' }
              ] }
        ];
        const pluginInstances = [];
        const mimeList = [];
        pluginsData.forEach((pd) => {
            const mimes = [];
            pd.mimeTypes.forEach((md) => {
                const mime = {
                    type: md.type,
                    description: md.description,
                    suffixes: md.suffixes,
                    enabledPlugin: null
                };
                mimes.push(mime);
                mimeList.push(mime);
            });
            const plugin = {
                name: pd.name,
                filename: pd.filename,
                description: pd.description,
                length: mimes.length,
                item: function(i) { return mimes[i] || null; },
                namedItem: function() { return null; }
            };
            for (let i = 0; i < mimes.length; i++) {
                plugin[i] = mimes[i];
                mimes[i].enabledPlugin = plugin;
            }
            pluginInstances.push(plugin);
        });
        const pluginArray = [];
        for (let i = 0; i < pluginInstances.length; i++) {
            pluginArray[i] = pluginInstances[i];
        }
        pluginArray.length = pluginInstances.length;
        pluginArray.item = function(i) { return pluginInstances[i] || null; };
        pluginArray.namedItem = function(name) {
            for (let j = 0; j < pluginInstances.length; j++) {
                if (pluginInstances[j].name === name) { return pluginInstances[j]; }
            }
            return null;
        };
        pluginArray.refresh = function() {};
        pluginArray[Symbol.iterator] = Array.prototype[Symbol.iterator];

        const mimeTypeArray = [];
        for (let i = 0; i < mimeList.length; i++) {
            mimeTypeArray[i] = mimeList[i];
        }
        mimeTypeArray.length = mimeList.length;
        mimeTypeArray.item = function(i) { return mimeList[i] || null; };
        mimeTypeArray.namedItem = function(type) {
            for (let j = 0; j < mimeList.length; j++) {
                if (mimeList[j].type === type) { return mimeList[j]; }
            }
            return null;
        };
        mimeTypeArray[Symbol.iterator] = Array.prototype[Symbol.iterator];

        if (typeof Plugin !== 'undefined' && Plugin.prototype) {
            pluginInstances.forEach(function(p) {
                try { Object.setPrototypeOf(p, Plugin.prototype); } catch (pe) {}
            });
        }
        if (typeof MimeType !== 'undefined' && MimeType.prototype) {
            mimeList.forEach(function(m) {
                try { Object.setPrototypeOf(m, MimeType.prototype); } catch (me) {}
            });
        }
        try {
            if (typeof PluginArray !== 'undefined' && PluginArray.prototype) {
                Object.setPrototypeOf(pluginArray, PluginArray.prototype);
            }
        } catch (pae) {}
        try {
            if (typeof MimeTypeArray !== 'undefined' && MimeTypeArray.prototype) {
                Object.setPrototypeOf(mimeTypeArray, MimeTypeArray.prototype);
            }
        } catch (mae) {}

        return { pluginArray: pluginArray, mimeTypeArray: mimeTypeArray };
    }

    const built = buildPluginMimeSurface();
    Object.defineProperty(navigator, 'plugins', {
        get: function() { return built.pluginArray; },
        configurable: true,
        enumerable: true
    });
    Object.defineProperty(navigator, 'mimeTypes', {
        get: function() { return built.mimeTypeArray; },
        configurable: true,
        enumerable: true
    });

    try {
        Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
            get: function() { return HW_CORES; },
            configurable: true
        });
    } catch (e1) {}

    try {
        Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
            get: function() { return HW_MEM; },
            configurable: true
        });
    } catch (e2) {}

    try {
        Object.defineProperty(navigator, 'doNotTrack', {
            get: function() { return '1'; },
            configurable: true
        });
    } catch (e3) {}

    try {
        if (typeof globalThis !== 'undefined') {
            Object.defineProperty(globalThis, 'globalPrivacyControl', {
                value: false,
                configurable: true,
                writable: true
            });
        }
    } catch (e4) {}

    try {
        if (navigator.globalPrivacyControl === undefined) {
            Object.defineProperty(navigator, 'globalPrivacyControl', {
                get: function() { return false; },
                configurable: true
            });
        }
    } catch (e5) {}

    try {
        const _tsWebglVendor = __WEBGL_VENDOR__;
        const _tsWebglRenderer = __WEBGL_RENDERER__;
        const _origGetParameter = WebGLRenderingContext.prototype.getParameter;
        function tsWebgl1GetParameter(parameter) {
            if (parameter === 37445) {
                return _tsWebglVendor;
            }
            if (parameter === 37446) {
                return _tsWebglRenderer;
            }
            return _origGetParameter.apply(this, arguments);
        }
        tsWebgl1GetParameter.toString = function() {
            return 'function getParameter() { [native code] }';
        };
        WebGLRenderingContext.prototype.getParameter = tsWebgl1GetParameter;
        if (typeof WebGL2RenderingContext !== 'undefined' && WebGL2RenderingContext.prototype) {
            const _origGetParameter2 = WebGL2RenderingContext.prototype.getParameter;
            function tsWebgl2GetParameter(parameter) {
                if (parameter === 37445) {
                    return _tsWebglVendor;
                }
                if (parameter === 37446) {
                    return _tsWebglRenderer;
                }
                return _origGetParameter2.apply(this, arguments);
            }
            tsWebgl2GetParameter.toString = function() {
                return 'function getParameter() { [native code] }';
            };
            WebGL2RenderingContext.prototype.getParameter = tsWebgl2GetParameter;
        }
    } catch (gle) {}

    const GREASE_BRAND = __GREASE_BRAND__;
    const GREASE_MAJOR = __GREASE_MAJOR__;
    const GREASE_FULL_VERSION = __GREASE_FULL_VERSION__;
    const brandsStatic = [
        { brand: 'Google Chrome', version: CHROME_MAJOR },
        { brand: 'Chromium', version: CHROME_MAJOR },
        { brand: GREASE_BRAND, version: GREASE_MAJOR }
    ];
    const fullBrandList = [
        { brand: 'Google Chrome', version: UA_FULL_VERSION },
        { brand: 'Chromium', version: UA_FULL_VERSION },
        { brand: GREASE_BRAND, version: GREASE_FULL_VERSION }
    ];

    try {
        const uadShim = {
            brands: brandsStatic,
            mobile: false,
            platform: UACH_PLATFORM,
            getHighEntropyValues: function(hints) {
                const full = {
                    architecture: 'x86',
                    bitness: '64',
                    brands: brandsStatic,
                    fullVersionList: fullBrandList,
                    formFactors: ['Desktop'],
                    model: '',
                    platform: UACH_PLATFORM,
                    platformVersion: __PLAT_VER_S__,
                    uaFullVersion: UA_FULL_VERSION,
                    fullVersion: UA_FULL_VERSION,
                    wow64: false
                };
                if (!hints || typeof hints[Symbol.iterator] !== 'function') {
                    return Promise.resolve(full);
                }
                const arr = [];
                try {
                    for (const it = hints[Symbol.iterator](), st; !(st = it.next()).done; ) {
                        arr.push(st.value);
                    }
                } catch (eh) {
                    return Promise.resolve(full);
                }
                if (arr.length === 0) {
                    return Promise.resolve(full);
                }
                const out = {};
                for (let i = 0; i < arr.length; i++) {
                    const k = arr[i];
                    if (Object.prototype.hasOwnProperty.call(full, k)) {
                        out[k] = full[k];
                    }
                }
                return Promise.resolve(out);
            },
            toJSON: function() {
                return { brands: brandsStatic, mobile: false, platform: UACH_PLATFORM };
            }
        };
        Object.defineProperty(navigator, 'userAgentData', {
            get: function() { return uadShim; },
            configurable: true
        });
    } catch (e6) {}

    (function installNavigatorGpuShim() {
        try {
            if (typeof window.GPU === 'undefined') {
                window.GPU = function GPU() {};
            }
            try {
                delete Navigator.prototype.gpu;
            } catch (d0) {}
            try {
                delete navigator.gpu;
            } catch (dg) {}
            const limits = {
                maxTextureDimension1D: 8192,
                maxTextureDimension2D: 8192,
                maxTextureDimension3D: 2048,
                maxTextureArrayLayers: 2048,
                maxBindGroups: 4,
                maxBindingsPerBindGroup: 1000,
                maxDynamicUniformBuffersPerPipelineLayout: 10,
                maxDynamicStorageBuffersPerPipelineLayout: 8,
                maxSampledTexturesPerShaderStage: 16,
                maxSamplersPerShaderStage: 16,
                maxStorageBuffersPerShaderStage: 10,
                maxStorageTexturesPerShaderStage: 8,
                maxUniformBuffersPerShaderStage: 12,
                maxUniformBufferBindingSize: 65536,
                maxStorageBufferBindingSize: 134217728,
                minUniformBufferOffsetAlignment: 256,
                minStorageBufferOffsetAlignment: 256,
                maxVertexBuffers: 8,
                maxBufferSize: 268435456,
                maxVertexAttributes: 16,
                maxVertexBufferArrayStride: 2048,
                maxInterStageShaderVariables: 16,
                maxColorAttachments: 8,
                maxComputeWorkgroupStorageSize: 32768,
                maxComputeInvocationsPerWorkgroup: 256,
                maxComputeWorkgroupSizeX: 256,
                maxComputeWorkgroupSizeY: 256,
                maxComputeWorkgroupSizeZ: 64,
                maxComputeWorkgroupsPerDimension: 65535
            };
            const features = new Set([
                'depth-clip-control',
                'depth32float-stencil8',
                'texture-compression-bc',
                'timestamp-query',
                'indirect-first-instance',
                'shader-f16',
                'rg11b10ufloat-renderable',
                'bgra8unorm-storage',
                'float32-filterable'
            ]);
            const adapter = {
                isFallbackAdapter: false,
                features: features,
                limits: limits,
                requestAdapterInfo: function() {
                    return Promise.resolve({
                        vendor: __WEBGPU_VENDOR__,
                        architecture: 'x86_64',
                        device: __WEBGPU_DEVICE__,
                        description: ''
                    });
                },
                requestDevice: function() {
                    return Promise.resolve({
                        features: new Set(),
                        limits: limits,
                        lost: new Promise(function() {}),
                        queue: {
                            submit: function() {},
                            onSubmittedWorkDone: function() { return Promise.resolve(); }
                        },
                        destroy: function() {}
                    });
                }
            };
            const gpuInterface = {
                wgslLanguageFeatures: new Set(['readonly_and_readwrite_storage_textures']),
                getPreferredCanvasFormat: function() {
                    return 'bgra8unorm';
                },
                requestAdapter: function() {
                    return Promise.resolve(adapter);
                }
            };
            Object.defineProperty(Navigator.prototype, 'gpu', {
                configurable: true,
                get: function() {
                    return gpuInterface;
                }
            });
        } catch (e7) {}
    })();

    setTimeout(function() {
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
                get: function() { return HW_CORES; },
                configurable: true
            });
        } catch (sh1) {}
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
                get: function() { return HW_MEM; },
                configurable: true
            });
        } catch (sh2) {}
    }, 0);
    function trialsSpiderPatchHwInit() {
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'hardwareConcurrency', {
                get: function() { return HW_CORES; },
                configurable: true
            });
        } catch (ih1) {}
        try {
            Object.defineProperty(Object.getPrototypeOf(navigator), 'deviceMemory', {
                get: function() { return HW_MEM; },
                configurable: true
            });
        } catch (ih2) {}
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', trialsSpiderPatchHwInit);
    } else {
        trialsSpiderPatchHwInit();
    }

    const originalQuery = window.navigator.permissions && window.navigator.permissions.query;
    if (typeof originalQuery === 'function') {
        window.navigator.permissions.query = function(parameters) {
            const name = parameters && parameters.name;
            if (name === 'notifications') {
                if (typeof window.Notification !== 'undefined') {
                    return Promise.resolve({ state: window.Notification.permission || 'default', onchange: null });
                }
                return Promise.resolve({ state: 'default', onchange: null });
            }
            if (name === 'push' || name === 'midi' || name === 'clipboard-read' || name === 'clipboard-write') {
                return Promise.resolve({ state: 'prompt', onchange: null });
            }
            try {
                const p = originalQuery.call(window.navigator.permissions, parameters);
                if (p && typeof p.then === 'function') {
                    return p.catch(function() {
                        return { state: 'prompt', onchange: null };
                    });
                }
                return p;
            } catch (err) {
                return Promise.resolve({ state: 'prompt', onchange: null });
            }
        };
    }
})();
""".replace("__NAV_USER_AGENT__", nav_ua_js)
        .replace("__CHROME_MAJOR__", major_js)
        .replace("__UA_FULL_VERSION__", full_ver_js)
        .replace("__UACH_PLATFORM__", plat_js)
        .replace("__PLAT_VER_S__", plat_ver_js)
        .replace("__GREASE_BRAND__", grease_brand_js)
        .replace("__GREASE_MAJOR__", grease_major_js)
        .replace("__GREASE_FULL_VERSION__", grease_full_js)
        .replace("__WEBGPU_VENDOR__", gpu_vendor_js)
        .replace("__WEBGPU_DEVICE__", gpu_device_js)
        .replace("__WEBGL_VENDOR__", webgl_vendor_js)
        .replace("__WEBGL_RENDERER__", webgl_renderer_js)
        .replace("__HW_CORES__", str(cores))
        .replace("__HW_MEM__", str(mem))
    )

    webdriver_block = """
// ============ WebDriver 反检测脚本 ============
// 先删原型/实例上的 webdriver, 再挂 getter 返回 false;
// 勿在 ``webdriver === false`` 后再 delete（否则变 undefined, CreepJS webDriverIsOn 仍 true）
try {
    delete Object.getPrototypeOf(navigator).webdriver;
} catch (e0) {}
try {
    delete navigator.webdriver;
} catch (e1) {}
try {
    if (window.navigator) {
        try {
            delete Object.getPrototypeOf(window.navigator).webdriver;
        } catch (e2) {}
        try {
            delete window.navigator.webdriver;
        } catch (e3) {}
    }
} catch (e4) {}
Object.keys(window).forEach(key => {
    if (key.toLowerCase().includes('selenium') ||
        key.toLowerCase().includes('webdriver') ||
        key.toLowerCase().includes('driver')) {
        try {
            delete window[key];
        } catch (e) {}
    }
});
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
    app: { isInstalled: false }
};
Object.defineProperty(navigator, 'languages', {
    get: () => ['zh-CN', 'zh', 'en', 'en-US'],
    configurable: true
});
Object.defineProperty(document, '$cdc_', { get: () => undefined, configurable: true });
Object.defineProperty(document, '$chrome_asyncScriptInfo', { get: () => undefined, configurable: true });
if (window.navigator.driver) {
    delete window.navigator.driver;
}
Object.defineProperty(navigator, 'webdriver', {
    get: function() { return false; },
    configurable: true,
    enumerable: false
});
if ('webDriver' in navigator) {
    Object.defineProperty(navigator, 'webDriver', { get: () => false, configurable: true, enumerable: false });
}
if ('WebDriver' in navigator) {
    Object.defineProperty(navigator, 'WebDriver', { get: () => false, configurable: true, enumerable: false });
}
"""

    inner = webdriver_block + fingerprint
    return "(function() {\n    if (typeof window === 'undefined' || typeof document === 'undefined') { return; }\n" + inner + "\n})();"


ANTIDETECT_INIT_SCRIPT = build_antidetect_init_script_from_config(BrowserConfig())

# endregion


# region config.ini 加载 BrowserConfig
def load_browser_config(config: ConfigParser, logger: Logger | None = None) -> BrowserConfig:
    """从 ConfigParser 构建 BrowserConfig，用于兼容传入 ConfigParser 的调用方。"""
    # 先使用默认配置，再按 config.ini 覆盖显式项
    browser_config = BrowserConfig()
    browser_config.headless = config.getboolean(BROWSER_SECTION, BROWSER_HEADLESS, fallback=True)
    browser_config.slow_mo = config.getint(BROWSER_SECTION, BROWSER_SLOW_MO, fallback=500)
    # config.ini 中 page_timeout 单位为秒，BrowserConfig 与 Playwright 使用毫秒
    browser_config.page_timeout = config.getint(BROWSER_SECTION, BROWSER_PAGE_TIMEOUT, fallback=60) * 1000
    browser_config.step_timeout_sec = max(
        1,
        config.getint(BROWSER_SECTION, BROWSER_STEP_TIMEOUT, fallback=300),
    )
    browser_config.viewport_width = config.getint(BROWSER_SECTION, BROWSER_VIEWPORT_WIDTH, fallback=1920)
    browser_config.viewport_height = config.getint(BROWSER_SECTION, BROWSER_VIEWPORT_HEIGHT, fallback=1080)
    browser_config.locale = config.get(BROWSER_SECTION, BROWSER_LOCALE, fallback="zh-CN")
    browser_config.timezone = config.get(BROWSER_SECTION, BROWSER_TIMEZONE, fallback="Asia/Shanghai")
    _perms = config.get(BROWSER_SECTION, BROWSER_PERMISSIONS, fallback="geolocation")
    # 权限字段支持逗号分隔；为空时保留默认 geolocation
    browser_config.permissions = [s.strip() for s in _perms.split(",") if s.strip()] if _perms else ["geolocation"]
    # 指纹相关字段：os_platform / browser_version / 硬件档位，影响 UA 与 Client Hints 一致性
    browser_config.os_platform = config.get(
        BROWSER_SECTION,
        BROWSER_OS_PLATFORM,
        fallback=browser_config.os_platform,
    )
    browser_config.browser_version = config.get(
        BROWSER_SECTION,
        BROWSER_VERSION,
        fallback=browser_config.browser_version,
    )
    browser_config.hardware_concurrency = config.getint(
        BROWSER_SECTION,
        BROWSER_HARDWARE_CONCURRENCY,
        fallback=browser_config.hardware_concurrency,
    )
    browser_config.device_memory_gb = config.getint(
        BROWSER_SECTION,
        BROWSER_DEVICE_MEMORY_GB,
        fallback=browser_config.device_memory_gb,
    )
    browser_config.geolocation = _parse_geolocation_config(
        config.get(BROWSER_SECTION, BROWSER_GEOLOCATION, fallback=""),
        logger,
    )
    browser_config.user_agent = config.get(BROWSER_SECTION, BROWSER_USER_AGENT, fallback="")
    if not (browser_config.user_agent or "").strip():  # 未配置 UA 时按平台和版本生成默认 Chrome UA
        bv = (browser_config.browser_version or "120.0.0.0").strip()
        browser_config.user_agent = f"Mozilla/5.0 ({browser_config.os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{bv} Safari/537.36"
    browser_config.ignore_https_errors = config.getboolean(BROWSER_SECTION, BROWSER_IGNORE_HTTPS_ERRORS, fallback=False)
    if logger:  # 调用方传入日志器时输出最终浏览器配置，便于排查采集环境
        logger.info("  无头模式: {}", browser_config.headless)
        logger.info("  慢速模式: {} ms", browser_config.slow_mo)
        logger.info("  页面超时: {} ms", browser_config.page_timeout)
        logger.info("  单步 watchdog 超时: {} s", browser_config.step_timeout_sec)
        logger.info("  视口尺寸: {} x {}", browser_config.viewport_width, browser_config.viewport_height)
        logger.info("  语言区域: {}", browser_config.locale)
        logger.info("  时区: {}", browser_config.timezone)
        logger.info("  权限: {}", browser_config.permissions)
        logger.info("  系统平台: {}", browser_config.os_platform)
        logger.info("  浏览器版本: {}", browser_config.browser_version)
        ua = browser_config.user_agent or ""
        logger.info("  User-Agent: {}", ua[:80] + "..." if len(ua) > 80 else ua)
        logger.info("  地理位置: {}", browser_config.geolocation)

    return browser_config


def _parse_geolocation_config(
    raw: str,
    logger: Logger | None = None,
) -> dict[str, Any] | None:
    """解析 config.ini 中的 geolocation JSON 字符串为坐标 dict。

    Args:
        raw: config.ini 的 geolocation 原始字符串；为空时返回 None。
        logger: 可选日志记录器，解析失败时告警。

    Returns:
        含 latitude/longitude（及可选 accuracy）的 dict；无效或为空时返回 None。
    """
    text = (raw or "").strip()
    if not text:  # 未配置地理位置时不启用定位模拟
        return None
    try:
        # geolocation 使用 JSON 配置，避免多字段散落在 config.ini
        data = json.loads(text)
    except (ValueError, TypeError):
        if logger:  # 配置错误只告警，不阻断浏览器启动
            logger.warning("  geolocation 配置解析失败，已忽略: {}", text)
        return None
    if not isinstance(data, dict):  # 非对象 JSON 无法映射到 Playwright geolocation
        return None
    if data.get("latitude") is None or data.get("longitude") is None:  # 经纬度必须同时存在
        return None
    return data


# endregion

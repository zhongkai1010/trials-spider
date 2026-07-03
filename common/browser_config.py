from __future__ import annotations

import copy
import json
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
from common.browser_constants import DEFAULT_PAGE_HEADERS


# region 通用上下文参数与异步任务辅助
def browser_context_headers(browser_config: BrowserConfig) -> dict[str, str]:
    """生成页面级默认请求头。

    Args:
        browser_config: 浏览器配置，主要使用 locale 对齐 Accept-Language。

    Returns:
        可直接传给 Playwright ``set_extra_http_headers`` 的请求头字典。
    """
    headers = dict(DEFAULT_PAGE_HEADERS)
    accept_language = _accept_language_from_locale(browser_config.locale)
    if accept_language:  # locale 有效时让请求头语言与浏览器上下文保持一致
        headers["Accept-Language"] = accept_language
    return headers


def clone_browser_config(browser_config: BrowserConfig) -> BrowserConfig:
    """复制浏览器配置，供调用方隔离后续原地归一化操作。

    Args:
        browser_config: 原始浏览器配置。

    Returns:
        深拷贝后的浏览器配置。
    """
    # geolocation / permissions 等可变字段需要深拷贝，避免跨线程或跨 worker 共享污染
    return copy.deepcopy(browser_config)


def normalized_geolocation_options(geolocation: dict[str, Any] | None) -> dict[str, float] | None:
    """将配置中的 geolocation 归一化为 Playwright 可接受的坐标参数。

    Args:
        geolocation: 配置中的地理位置字典。

    Returns:
        含 latitude/longitude/accuracy 的坐标字典；配置无效时返回 None。
    """
    if not isinstance(geolocation, dict):  # 非 dict 无法映射到 Playwright 坐标参数
        return None
    lat, lon = geolocation.get("latitude"), geolocation.get("longitude")
    if lat is None or lon is None:  # 经纬度必须成对出现，避免 Playwright 初始化失败
        return None
    try:
        # Playwright 要求经纬度为数字，配置文件中的字符串在这里统一转成 float
        options: dict[str, float] = {"latitude": float(lat), "longitude": float(lon)}
        acc = geolocation.get("accuracy")
        if acc is not None:  # accuracy 是可选字段，存在时一并归一化
            options["accuracy"] = float(acc)
    except (TypeError, ValueError):
        return None
    return options


def _accept_language_from_locale(locale: str | None) -> str:
    """按 locale 生成简洁的 Accept-Language 请求头。

    Args:
        locale: 浏览器语言区域。

    Returns:
        HTTP Accept-Language 请求头内容。
    """
    loc = (locale or "").strip()
    if not loc:  # 未配置语言时保留默认请求头
        return ""
    primary = loc.split("-")[0].strip()
    if primary and primary != loc:  # zh-CN -> zh-CN,zh;q=0.9,en;q=0.8
        return f"{loc},{primary};q=0.9,en;q=0.8"
    if primary == "en":  # 英文环境不追加中文兜底，避免请求头与 locale 冲突
        return "en,en-US;q=0.9"
    return f"{loc},en;q=0.8"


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
    ``common.browser_fingerprint`` 统一生成.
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
    options = normalized_geolocation_options(data if isinstance(data, dict) else None)
    if options is None:  # 非对象 JSON 或坐标缺失时不启用定位模拟
        return None
    return options


# endregion

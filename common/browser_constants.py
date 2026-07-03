from __future__ import annotations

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

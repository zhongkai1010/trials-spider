"""Web 业务 MySQL 连接常量。

与 ``apps/synchronize/config.ini`` 的 ``[database]`` 及 ``.cursor/mcp.json`` 中
``mcp-mysql-web-db`` 默认值对齐；可通过环境变量 ``WEB_MYSQL_*`` 覆盖。
"""

from __future__ import annotations

import os


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip()


WEB_MYSQL_HOST: str = _env_str("WEB_MYSQL_HOST", "127.0.0.1")
WEB_MYSQL_PORT: int = int(_env_str("WEB_MYSQL_PORT", "33061"))
WEB_MYSQL_USER: str = _env_str("WEB_MYSQL_USER", "root")
WEB_MYSQL_PASSWORD: str = _env_str("WEB_MYSQL_PASSWORD", "123456")
WEB_MYSQL_DATABASE: str = _env_str("WEB_MYSQL_DATABASE", "trials-web-api")

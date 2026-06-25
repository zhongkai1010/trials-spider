"""syn_mysql 公共配置加载函数。"""

from __future__ import annotations

from configparser import ConfigParser


def load_web_mysql_config(config: ConfigParser, sec: str = "", db_sec: str = "database") -> dict:
    """从 [database] 节加载 Web MySQL 连接配置。

    Args:
        config: ConfigParser 实例。
        sec: 当前 worker 节名。
        db_sec: 数据库配置节名，默认 "database"。

    Returns:
        Web MySQL 连接参数字典。
    """

    def _g(key: str, fallback: str = "") -> str:
        return config.get(db_sec, key, fallback=fallback).strip()

    return {
        "web_db_host": _g("web_db_host", "127.0.0.1") or "127.0.0.1",
        "web_db_port": config.getint(db_sec, "web_db_port", fallback=33061),
        "web_db_user": _g("web_db_user", "root") or "root",
        "web_db_password": _g("web_db_password", ""),
        "web_db_database": _g("web_db_database", "trials-web-api") or "trials-web-api",
        "busy_timeout_ms": config.getint(db_sec, "busy_timeout_ms", fallback=60000),
        "use_wal_mode": config.getboolean(db_sec, "use_wal_mode", fallback=True),
    }

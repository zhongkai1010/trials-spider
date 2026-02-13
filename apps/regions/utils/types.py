"""Regions 各 worker 配置数据类型.

各 dataclass 仅包含对应 config.ini section 及明确依赖的字段，不含 [database]、[log]；
需数据库时由 run 通过 utils.config 或 common.database 获取。
"""

from dataclasses import dataclass


@dataclass
class XzqhMcaConfig:
    """[xzqh_mca] 采集全国行政区划信息配置."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""


@dataclass
class QuhuaConfig:
    """[quhua] 采集区划信息配置."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""


@dataclass
class ClassificationConfig:
    """[classification] 行政区域数据归类配置."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    thread_count: int = 10

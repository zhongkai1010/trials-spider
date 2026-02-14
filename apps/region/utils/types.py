"""Regions 各 worker 配置数据类型.

XzqhMcaConfig、DmfwMcaConfig 继承 common.database.DatabaseConfig，含数据库配置；
其余字段对应 config.ini 各 section。需 [log] 时由 run 通过 utils.config 获取。
"""

from dataclasses import dataclass

from common.database import DatabaseConfig


@dataclass
class XzqhMcaConfig(DatabaseConfig):
    """[xzqh_mca] 采集全国行政区划信息配置."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    web_url: str = ""
    download_dir: str = ""


@dataclass
class DmfwMcaConfig(DatabaseConfig):
    """[dmfw_mca] 采集国家地理信息数据库配置."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    get_list_url: str = ""
    batch_count: int = 10


@dataclass
class CountryCodeConfig:
    """[country_code] 国家/区划代码配置（占位，可扩展）."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""


@dataclass
class ClassificationConfig:
    """[classification] 行政区域数据归类配置."""

    name: str = ""
    enabled: bool = True
    log_filename: str = ""
    thread_count: int = 10

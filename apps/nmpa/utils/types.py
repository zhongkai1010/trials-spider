"""NMPA 模块类型定义：仅包含 config.ini 各节点自身参数。

[database] 通过 run 中 database_config_from_config 获取后传入 task；
各 worker 配置类若需数据库则继承 DatabaseConfig，由 config 加载时合并。
"""

from dataclasses import dataclass

from common.browser import BrowserConfig
from common.database import DatabaseConfig


@dataclass
class NMPAConfig:
    """NMPA 公共配置 [nmpa]。"""

    # TODO: 按业务补充字段
    pass


@dataclass
class NMPAWorkerConfig(NMPAConfig, DatabaseConfig):
    """通用 worker 配置（不含 browser）。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    target_url: str = ""


@dataclass
class AcceptedConfig(NMPAConfig, BrowserConfig, DatabaseConfig):
    """受理品种目录抓取配置 [accepted] + [nmpa] + [browser] + [database]。"""

    name: str = "采集受理品种目录"
    log_filename: str = "nmpa_accepted.log"
    enabled: bool = True
    target_url: str = ""
    thread_count: int = 5

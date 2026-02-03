"""CDE 模块类型定义：仅包含 config.ini 各节点自身参数，不含 [database]/[browser]/[log] 等公共配置。"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from common.browser import BrowserConfig
from common.database import DatabaseConfig


@dataclass
class CDEConfig:
    """CDE 配置 [cde]（带默认值以便 ScraperConfig 多重继承时满足 dataclass 字段顺序）"""

    target_url: str = ""
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""


@dataclass
class ScraperConfig(CDEConfig, DatabaseConfig, BrowserConfig):
    """抓取任务配置 [scraper]，聚合 CDE / 数据库 / 浏览器配置，传一份即可。"""

    name: str = ""
    log_filename: str = ""
    max_refresh_retries: int = 5
    thread_count: int = 1
    db_batch_size: int = 100
    max_quantity: int = -1


@dataclass
class UpdateConfig(CDEConfig, BrowserConfig):
    """滚动更新配置 [update]，聚合 CDE / 浏览器配置。"""

    name: str = ""
    log_filename: str = ""
    max_quantity: int = 0
    thread_count: int = 1
    file_batch_size: int = 100
    max_refresh_retries: int = 2


@dataclass
class ParserConfig(DatabaseConfig):
    """数据解析配置 [parser]，聚合数据库配置。"""

    name: str = ""
    parser_dir: Path = field(default_factory=lambda: Path("."))
    ignore_file: Path = field(default_factory=lambda: Path("."))
    thread_count: int = 1
    db_batch_size: int = 100
    file_batch_size: int = 100


@dataclass
class InstitutionConfig(DatabaseConfig):
    """机构提取配置 [institution]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1


@dataclass
class InvestigatorConfig(DatabaseConfig):
    """研究者提取配置 [investigator]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1


@dataclass
class SponsorConfig(DatabaseConfig):
    """申办方提取配置 [sponsor]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1


@dataclass
class CheckConfig:
    """文件完整性检查配置 [check]"""

    name: str
    thread_count: int
    compare_dir: str
    check_record_file: str
    max_file_size: int


@dataclass
class CompareConfig(DatabaseConfig):
    """数据对比配置 [compare]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    compare_dir: str = ""
    compared_file: str = ""


@dataclass
class ArchiveConfig(DatabaseConfig):
    """数据归档配置 [archive]，聚合数据库配置。"""

    name: str = ""
    download_path: Path = field(default_factory=lambda: Path("."))
    compare_path: Path = field(default_factory=lambda: Path("."))
    status_file: Path = field(default_factory=lambda: Path("."))


@dataclass
class UnregisterConfig(DatabaseConfig):
    """注销记录检测配置 [unregister]，聚合数据库配置。"""

    name: str = ""
    compare_dir: str = ""


@dataclass
class MergeConfig:
    """文件合并配置 [merge]"""

    name: str
    merge_dir: Optional[Path]
    target_dir: Optional[Path]


@dataclass
class ErratumConfig(CDEConfig, BrowserConfig):
    """勘误/错误处理配置 [erratum]，聚合 CDE / 浏览器配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = False
    max_refresh_retries: int = 5

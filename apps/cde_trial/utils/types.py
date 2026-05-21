"""CDE 模块类型定义：仅包含 config.ini 各节点自身参数，不含 [database]/[browser]/[log] 等公共配置。"""

from dataclasses import dataclass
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
    max_errors: int = 20
    max_browser_restarts: int = 3


@dataclass
class ParserConfig(CDEConfig, DatabaseConfig):
    """数据解析配置 [parser]，聚合 [cde] 与数据库配置。

    解析目录为 download_dir，忽略文件为 download_dir / ignore_file。
    """

    name: str = ""
    thread_count: int = 1
    db_batch_size: int = 100
    file_batch_size: int = 100


@dataclass
class InstitutionConfig(DatabaseConfig):
    """机构提取配置 [institution]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 100


@dataclass
class InvestigatorConfig(DatabaseConfig):
    """研究者提取配置 [investigator]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 100


@dataclass
class SponsorConfig(DatabaseConfig):
    """申办方提取配置 [sponsor]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 100


@dataclass
class DrugConfig(DatabaseConfig):
    """试验药物提取配置 [drug]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 100


@dataclass
class EthicsConfig(DatabaseConfig):
    """伦理委员会信息提取配置 [ethics]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 100


@dataclass
class CheckConfig(CDEConfig):
    """文件完整性检查配置 [check]，聚合 [cde]。检查目录与记录文件使用 [cde] 的 save_dir、status_file。"""

    name: str = ""
    thread_count: int = 1


@dataclass
class ArchiveConfig(CDEConfig, DatabaseConfig):
    """数据归档配置 [archive]，聚合 [cde] 与数据库配置。

    下载/归档目录与状态文件使用 [cde] 的 download_dir、save_dir、status_file。
    """

    name: str = ""


@dataclass
class UnregisterConfig(CDEConfig, DatabaseConfig, BrowserConfig):
    """注销记录检测配置 [unregister]，聚合 [cde] / 数据库 / 浏览器配置。"""

    name: str = ""
    thread_count: int = 20


@dataclass
class MergeConfig(CDEConfig):
    """文件合并配置 [merge]，聚合 [cde]。合并目录使用 [cde] 的 save_dir。"""

    name: str = ""
    target_dir: Optional[Path] = None


@dataclass
class ErratumConfig(CDEConfig, BrowserConfig):
    """勘误/错误处理配置 [erratum]，聚合 CDE / 浏览器配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = False
    max_refresh_retries: int = 5


@dataclass
class CompareConfig(CDEConfig, DatabaseConfig):
    """数据对比配置 [compare]，聚合 [cde] 与数据库配置。比较目录与已比较记录文件使用 [cde] 的 save_dir、status_file。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 50


@dataclass
class StatisticsConfig(DatabaseConfig):
    """试验统计指标计算配置 [statistics]，聚合数据库配置。"""

    name: str = ""
    thread_count: int = 1
    batch_size: int = 100

"""ChiCTR 模块类型定义: 仅包含 config.ini 各节点自身参数, 不含 [log] 等公共配置.

[database] 通过 run 中 database_config_from_config 获取后传入 task; 各 worker 配置类
若需数据库则继承 DatabaseConfig, 由 config 加载时合并.
"""

from dataclasses import dataclass
from typing import Optional

from common.browser import BrowserConfig
from common.database import DatabaseConfig


@dataclass
class ChiCTRConfig:
    """ChiCTR 公共配置 [chictr]."""

    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""


@dataclass
class ScraperConfig(ChiCTRConfig, BrowserConfig, DatabaseConfig):
    """列表抓取配置 [scraper] + [chictr] + [browser] + [database]."""

    name: str = "列表抓取"
    log_filename: str = "chictr_scraper.log"
    enabled: bool = True
    exists_cumulative_count: int = -1


@dataclass
class DownloadConfig(ChiCTRConfig, BrowserConfig, DatabaseConfig):
    """详情页下载配置 [download] + [chictr] + [browser] + [database]."""

    name: str = "详情页下载"
    log_filename: str = "chictr_download.log"
    enabled: bool = True
    thread_count: int = 5


@dataclass
class ParserConfig(ChiCTRConfig, DatabaseConfig):
    """详情页解析配置 [parser] + [chictr] + [database]."""

    name: str = "详情页解析"
    log_filename: str = "chictr_parser.log"
    enabled: bool = True
    thread_count: Optional[int] = None


@dataclass
class ArchiveConfig(ChiCTRConfig, DatabaseConfig):
    """文件归档配置 [archive] + [chictr] + [database]."""

    name: str = "文件归档"
    log_filename: str = "chictr_archive.log"
    enabled: bool = True
    thread_count: Optional[int] = None


@dataclass
class InstitutionConfig(ChiCTRConfig, DatabaseConfig):
    """机构信息解析配置 [institution] + [chictr] + [database]."""

    name: str = "机构信息解析"
    log_filename: str = "chictr_institution.log"
    enabled: bool = True
    thread_count: Optional[int] = None
    address_json_path: str = ""


@dataclass
class InvestigatorConfig(ChiCTRConfig, DatabaseConfig):
    """研究者信息解析配置 [investigator] + [chictr] + [database]."""

    name: str = "研究者信息解析"
    log_filename: str = "chictr_investigator.log"
    enabled: bool = True
    thread_count: Optional[int] = None
    address_json_path: str = ""


@dataclass
class ChangeScraperConfig(ChiCTRConfig, BrowserConfig, DatabaseConfig):
    """历史版本列表解析配置 [change_scraper] + [chictr] + [browser] + [database]."""

    name: str = "历史版本列表解析"
    log_filename: str = "chictr_change_scraper.log"
    enabled: bool = True
    thread_count: Optional[int] = None
    max_count: int = -1


@dataclass
class ChangeDownloadConfig(ChiCTRConfig, BrowserConfig, DatabaseConfig):
    """历史版本详情下载配置 [change_download] + [chictr] + [browser] + [database]."""

    name: str = "历史版本详情下载"
    log_filename: str = "chictr_change_download.log"
    enabled: bool = True
    thread_count: Optional[int] = None


@dataclass
class ChangeParserConfig(ChiCTRConfig, DatabaseConfig):
    """历史版本详情解析配置 [change_parser] + [chictr] + [database]."""

    name: str = "历史版本详情解析"
    log_filename: str = "chictr_change_parser.log"
    enabled: bool = True
    thread_count: Optional[int] = None


@dataclass
class StatusCheckConfig(ChiCTRConfig, BrowserConfig, DatabaseConfig):
    """试验状态检查配置 [status_check] + [chictr] + [browser] + [database]."""

    name: str = "试验状态检查"
    log_filename: str = "chictr_status_check.log"
    enabled: bool = True
    thread_count: Optional[int] = None

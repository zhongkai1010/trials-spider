"""CDE 模块类型定义：仅包含 config.ini 各节点自身参数，不含 [database]/[browser]/[log] 等公共配置。"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class CDEConfig:
    """CDE 配置 [cde]"""

    target_url: str
    download_dir: str
    save_dir: str
    status_file: str


@dataclass
class ScraperConfig:
    """抓取任务配置 [scraper]"""

    name: str
    log_filename: str
    max_refresh_retries: int
    thread_count: int
    file_batch_size: int
    max_pages: int


@dataclass
class UpdateConfig:
    """滚动更新配置 [update]"""

    name: str
    log_filename: str
    max_count: int
    thread_count: int
    save_dir: Path
    status_file: Path
    growth_factor: float
    file_batch_size: int
    max_refresh_retries: int


@dataclass
class ParserConfig:
    """数据解析配置 [parser]"""

    name: str
    parser_dir: Path
    ignore_file: Path
    thread_count: int
    db_batch_size: int
    file_batch_size: int


@dataclass
class InstitutionConfig:
    """机构提取配置 [institution]"""

    name: str
    thread_count: int


@dataclass
class InvestigatorConfig:
    """研究者提取配置 [investigator]"""

    name: str
    thread_count: int


@dataclass
class SponsorConfig:
    """申办方提取配置 [sponsor]"""

    name: str
    thread_count: int


@dataclass
class CheckConfig:
    """文件完整性检查配置 [check]"""

    name: str
    thread_count: int
    compare_dir: str
    check_record_file: str
    max_file_size: int


@dataclass
class CompareConfig:
    """数据对比配置 [compare]"""

    name: str
    thread_count: int
    compare_dir: str
    compared_file: str


@dataclass
class ArchiveConfig:
    """数据归档配置 [archive]"""

    name: str
    download_path: Path
    compare_path: Path
    status_file: Path


@dataclass
class UnregisterConfig:
    """注销记录检测配置 [unregister]"""

    name: str
    compare_dir: str


@dataclass
class MergeConfig:
    """文件合并配置 [merge]"""

    name: str
    merge_dir: Optional[Path]
    target_dir: Optional[Path]


@dataclass
class ErratumConfig:
    """勘误/错误处理配置 [erratum]"""

    name: str
    log_filename: str
    enabled: bool

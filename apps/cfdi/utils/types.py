"""CFDI 模块类型定义：仅包含 config.ini 各节点自身参数，不含 [database]/[browser]/[log] 等公共配置。"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class ScraperConfig:
    """抓取任务配置 [scraper] + [api] + [drug] + [medical_device]"""

    name: str
    log_filename: str
    enabled: bool
    # API 配置
    base_url: str
    retry_count: int
    timeout: float
    user_agent: str
    referer: str
    request_delay: float
    # 药物配置
    drug_start_page: int
    drug_page_size: int
    # 医疗器械配置
    medical_start_page: int
    medical_page_size: int


@dataclass
class UnregisterConfig:
    """注销记录检测配置 [unregister] + [api]"""

    name: str
    log_filename: str
    page_size: int
    enabled: bool
    # API 配置
    base_url: str
    timeout: float
    retry_count: int
    request_delay: float
    user_agent: str
    referer: str


@dataclass
class DownloadConfig:
    """数据下载配置 [download] + [api] + [database]（task 所需）"""

    name: str
    log_filename: str
    thread_count: int
    download_path: Path
    max_download_count: int
    enabled: bool
    # API 配置
    base_url: str
    timeout: float
    retry_count: int = 3
    request_delay: float = 1.0
    # 数据库（供 task 内建连接用）
    database_path: str = ""
    use_wal_mode: bool = True
    busy_timeout_ms: int = 30000


@dataclass
class UpdateConfig:
    """数据更新配置 [update] + [api]"""

    name: str
    log_filename: str
    thread_count: int
    download_path: Path
    max_page_count: int
    enabled: bool
    # API 配置
    base_url: str
    timeout: float


@dataclass
class ErratumConfig:
    """勘误配置 [erratum]"""

    name: str
    log_filename: str
    process_dir: Path
    temp_dir: Path
    enabled: bool


@dataclass
class ParserConfig:
    """数据解析配置 [parser]"""

    name: str
    log_filename: str
    html_dir: Path
    ignore_file: Optional[Path]
    thread_count: int
    enabled: bool


@dataclass
class AddressConfig:
    """地址解析配置 [address]"""

    name: str
    log_filename: str
    thread_count: int
    enabled: bool


@dataclass
class ProvinceConfig:
    """省份补全配置 [province]"""

    name: str
    log_filename: str
    thread_count: int
    enabled: bool


@dataclass
class GeocoderConfig:
    """地理编码配置 [geocoder]"""

    name: str
    log_filename: str
    request_delay: float
    enabled: bool


@dataclass
class InvestigatorConfig:
    """研究者数据同步配置 [investigator]"""

    name: str
    log_filename: str
    thread_count: int
    enabled: bool


@dataclass
class InspectionConfig:
    """监督检查数据同步配置 [inspection]"""

    name: str
    log_filename: str
    thread_count: int
    enabled: bool


@dataclass
class ArchiveConfig:
    """数据归档配置 [archive]"""

    name: str
    log_filename: str
    download_path: Path
    compare_path: Path
    enabled: bool


@dataclass
class ChangeConfig:
    """机构变更比较配置 [change]"""

    name: str
    log_filename: str
    compare_dir: Path
    compared_file: str
    enabled: bool


@dataclass
class MergeConfig:
    """文件合并配置 [merge]"""

    name: str
    log_filename: str
    merge_dir: Path
    target_dir: Path
    enabled: bool

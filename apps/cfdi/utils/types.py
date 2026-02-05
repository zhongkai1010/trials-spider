"""CFDI 模块类型定义：仅包含 config.ini 各节点自身参数，不含 [database]/[browser]/[log] 等公共配置。"""

from dataclasses import dataclass, field
from pathlib import Path

from common.database import DatabaseConfig


@dataclass
class CFDIConfig:
    """CFDI 公共配置 [cfdi]"""

    # 最大下载数
    """
    最大下载数
    """
    max_download_count: int = 500

    # 下载目录
    """
    下载目录
    支持的路径格式：
    - 绝对路径：D:\\projects\\spider-trials\\data\\cfdi
    - 相对路径：./data/cfdi（相对于 apps/cfdi 目录）
    注意：确保路径有写入权限，空间足够大
    推荐设置：使用绝对路径，与 download 模块的 download_path 保持一致
    """
    download_dir: str = ""

    # 保存目录
    """
    保存目录
    支持的路径格式：
    - 绝对路径：D:\\药物和医疗器械临床试验机构备案系统
    - 相对路径：./data/cfdi_save（相对于 apps/cfdi 目录）
    注意：确保路径有写入权限，空间足够大
    推荐设置：使用绝对路径，与 download 模块的 save_path 保持一致
    """
    save_dir: str = ""

    # 状态文件
    """
    状态文件
    支持的路径格式：
    - 绝对路径：D:\\projects\\spider-trials\\data\\cfdi\\status.json
    - 相对路径：./data/cfdi/status.json（相对于 apps/cfdi 目录）
    注意：确保路径有写入权限，空间足够大
    推荐设置：使用绝对路径，与 download 模块的 status_file 保持一致
    """
    status_file: str = ""


@dataclass
class APIConfig:
    """API 配置 [api]"""

    base_url: str = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"
    retry_count: int = 3
    timeout: float = 30.0
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    referer: str = "https://beian.cfdi.org.cn/"
    request_delay: float = 1.0


@dataclass
class ScraperConfig(CFDIConfig, APIConfig, DatabaseConfig):
    """抓取任务配置 [scraper] + [api] + [drug] + [medical_device]"""

    name: str = "数据抓取"
    log_filename: str = "cfdi_scraper.log"
    enabled: bool = True
    drug_start_page: int = 1
    drug_page_size: int = 4000
    medical_start_page: int = 1
    medical_page_size: int = 4000


@dataclass
class UnregisterConfig(CFDIConfig, APIConfig, DatabaseConfig):
    """注销记录检测配置 [unregister] + [api]"""

    name: str = "注销记录检测"
    log_filename: str = "cfdi_unregister.log"
    enabled: bool = True
    page_size: int = 5000


@dataclass
class DownloadConfig(CFDIConfig, APIConfig, DatabaseConfig):
    """数据下载配置 [download] + [api] + [database]（task 所需）"""

    name: str = "数据下载"
    log_filename: str = "cfdi_download.log"
    thread_count: int = 5
    enabled: bool = True


@dataclass
class UpdateConfig(CFDIConfig, APIConfig, DatabaseConfig):
    """数据更新配置 [update] + [api]"""

    name: str = "数据更新"
    log_filename: str = "cfdi_update.log"
    thread_count: int = 5
    update_count: int = 500
    enabled: bool = True


@dataclass
class ErratumConfig(CFDIConfig):
    """勘误配置 [erratum]"""

    name: str = "勘误"
    log_filename: str = "cfdi_erratum.log"
    enabled: bool = True


@dataclass
class ChangeConfig(CFDIConfig, DatabaseConfig):
    """机构变更比较配置 [change]"""

    name: str = "机构变更比较"
    log_filename: str = "cfdi_change.log"
    enabled: bool = True


@dataclass
class ParserConfig(CFDIConfig, DatabaseConfig):
    """数据解析配置 [parser]"""

    name: str = "数据解析"
    log_filename: str = "cfdi_parser.log"
    enabled: bool = True
    thread_count: int = 5


@dataclass
class AddressConfig(CFDIConfig, DatabaseConfig):
    """地址解析配置 [address]"""

    name: str = "地址解析"
    log_filename: str = "cfdi_address.log"
    thread_count: int = 5
    enabled: bool = True


@dataclass
class ProvinceConfig(CFDIConfig, DatabaseConfig):
    """省份补全配置 [province]"""

    name: str = "省份补全"
    log_filename: str = "cfdi_province.log"
    thread_count: int = 5
    enabled: bool = True


@dataclass
class GeocoderConfig(CFDIConfig, DatabaseConfig):
    """地理编码配置 [geocoder]"""

    name: str = "地理编码"
    log_filename: str = "cfdi_geocoder.log"
    request_delay: float = 1.0
    enabled: bool = True


@dataclass
class InvestigatorConfig(CFDIConfig, DatabaseConfig):
    """研究者数据同步配置 [investigator]"""

    name: str = "研究者数据同步"
    log_filename: str = "cfdi_investigator.log"
    thread_count: int = 5
    enabled: bool = True


@dataclass
class InspectionConfig(CFDIConfig, DatabaseConfig):
    """监督检查数据同步配置 [inspection]"""

    name: str = "监督检查数据同步"
    log_filename: str = "cfdi_inspection.log"
    thread_count: int = 5
    enabled: bool = True


@dataclass
class ArchiveConfig(CFDIConfig, DatabaseConfig):
    """数据归档配置 [archive] + [cfdi] + [database]，使用 download_dir、save_dir、database_path。"""

    name: str = "数据归档"
    log_filename: str = "cfdi_archive.log"
    enabled: bool = True

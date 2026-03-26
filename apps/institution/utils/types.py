"""机构名称清理与映射模块类型定义: 仅包含 config.ini 各节点自身参数, 不含 [log] 等公共配置.

[database] 通过 run 中 database_config_from_config 获取后传入 task; 各 worker 配置类
若需数据库则继承 DatabaseConfig, 由 config 加载时合并.
"""

from dataclasses import dataclass

from common.browser import BrowserConfig
from common.database import DatabaseConfig


@dataclass
class InstitutionConfig:
    """机构名称清理与映射公共配置 [institution]."""

    cde_db_path: str = ""
    cfdi_db_path: str = ""
    ctr_db_path: str = ""
    standard_file: str = ""


@dataclass
class CDEConfig(InstitutionConfig, DatabaseConfig):
    """CDE数据机构名称清理与映射配置 [cde] + [institution] + [database]."""

    name: str = "CDE数据机构名称清理与映射"
    log_filename: str = "chictr_scraper.log"
    enabled: bool = True
    thread_count: int = 20


@dataclass
class CTRConfig(InstitutionConfig, DatabaseConfig):
    """CTR数据机构名称清理与映射配置 [ctr] + [institution] + [database]."""

    name: str = "CTR数据机构名称清理与映射"
    log_filename: str = "ctr.log"
    enabled: bool = True
    thread_count: int = 20


@dataclass
class StandardConfig(InstitutionConfig, DatabaseConfig):
    """标准机构名称基础数据配置 [standard] + [institution] + [database]."""

    name: str = "标准机构名称基础数据"
    log_filename: str = "standard.log"
    enabled: bool = True


@dataclass
class CleansingConfig(InstitutionConfig, DatabaseConfig):
    """机构名称清理与映射配置 [cleansing] + [institution] + [database]."""

    name: str = "机构名称清理与映射"
    log_filename: str = "cleansing.log"
    enabled: bool = True
    thread_count: int = 20
    min_similarity_to_insert: float = 0.0


@dataclass
class CNBaiduBaikeConfig(InstitutionConfig, BrowserConfig, DatabaseConfig):
    """百度百科机构名称解析配置 [cn_baidu_baike] + [institution] + [database]."""

    name: str = "百度百科机构名称解析"
    log_filename: str = "cn_baidu_baike.log"
    enabled: bool = True
    thread_count: int = 20
    web_url: str = ""
    ignore_file: str = ""


@dataclass
class CNSimilarityConfig(InstitutionConfig, DatabaseConfig):
    """中文相似度匹配配置 [cn_similarity] + [institution] + [database]."""

    name: str = "中文相似度匹配"
    log_filename: str = "cn_similarity.log"
    enabled: bool = True
    thread_count: int = 20
    min_similarity_to_insert: float = 0.0
    # True: 候选有省时只在同 (省, 市) 标准名 + 标准库未填省 的集合内算相似度
    similarity_use_province_bucket: bool = True
    # 候选有省/市但该桶与未填省合并后仍为空时, 是否回退为全量标准名列表
    similarity_fallback_all_when_bucket_empty: bool = True


@dataclass
class CNClassificationConfig(InstitutionConfig, DatabaseConfig):
    """中文机构相似度归类配置 [cn_classification] + [institution] + [database]."""

    name: str = "中文相似度归类"
    enabled: bool = True
    thread_count: int = 20
    similarity_followup_above: float = 0.0


@dataclass
class CNMatchConfig(InstitutionConfig, DatabaseConfig):
    """中文匹配配置 [cn_match] + [institution] + [database]."""

    name: str = "中文匹配"
    log_filename: str = "cn_match.log"
    enabled: bool = True
    thread_count: int = 20
    standard_address_json_file: str = ""


@dataclass
class CNApiConfig(InstitutionConfig, DatabaseConfig):
    """中文机构 API 配置 [cn_api] + [institution] + [database]."""

    name: str = "中文机构 API"
    log_filename: str = "cn_api.log"
    enabled: bool = True
    api_key: str = ""
    api_url: str = ""

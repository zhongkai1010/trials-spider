"""NMPA 模块类型定义。

各 worker 配置类均继承 NMPAConfig + BrowserConfig + DatabaseConfig，
由 config 加载时合并 [nmpa]、[browser]、[database] 及 section 自身参数。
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
class NMPAWorkerConfigBase(NMPAConfig, BrowserConfig, DatabaseConfig):
    """Worker 配置基类：合并 [nmpa] + [browser] + [database] + section 公共字段。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    target_url: str = ""


@dataclass
class AcceptedConfig(NMPAWorkerConfigBase):
    """受理品种目录抓取配置 ``[accept]``（worker 目录 ``1_accept``）。"""

    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class ReviewConfig(NMPAWorkerConfigBase):
    """审评进度配置 ``[accept_review]``（worker 目录 ``2_accept_review``）。"""

    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class PublicityNewConfig(NMPAWorkerConfigBase):
    """新报品种公示配置 ``[review_new]``（worker 目录 ``3_review_new``）。"""
    pass


@dataclass
class PublicitySupplementConfig(NMPAWorkerConfigBase):
    """补充申请公示配置 ``[review_supplement]``（worker 目录 ``4_review_supplement``）。"""
    pass


@dataclass
class PublicityDirectConfig(NMPAWorkerConfigBase):
    """直接审批公示配置 ``[review_direct]``（worker 目录 ``5_review_direct``）。"""
    pass


@dataclass
class ConsultationConfig(NMPAWorkerConfigBase):
    """沟通交流配置 [consultation]。"""
    pass


@dataclass
class PriorityConfig(NMPAWorkerConfigBase):
    """优先审评配置 [priority]。"""
    pass


@dataclass
class BreakthroughConfig(NMPAWorkerConfigBase):
    """突破性治疗配置 [breakthrough]。"""
    pass


@dataclass
class ProblemConfig(NMPAWorkerConfigBase):
    """共性问题公示配置 [problem]。"""
    pass


@dataclass
class ImplicitConfig(NMPAWorkerConfigBase):
    """临床试验默示许可配置 [implicit]。"""
    pass


@dataclass
class MarketConfig(NMPAWorkerConfigBase):
    """上市药品配置 [market]。"""
    pass


@dataclass
class MaterialApiConfig(NMPAWorkerConfigBase):
    """原料药登记配置 [material_api]。"""
    pass


@dataclass
class MaterialCertificateConfig(NMPAWorkerConfigBase):
    """药用辅料登记配置 [material_certificate]。"""
    pass


@dataclass
class MaterialPackageConfig(NMPAWorkerConfigBase):
    """药包材登记配置 [material_package]。"""
    pass


@dataclass
class DrugConfig(NMPAWorkerConfigBase):
    """药品目录配置 [drug]。"""

    max_browser_restarts: int = 5
    max_pages: int = -1
    #: 详情页 HTML 保存目录（步骤 7 落盘；步骤 9 解析入库）
    save_dir: str = ""


@dataclass
class ConditionalConfig(NMPAWorkerConfigBase):
    """附条件批准品种配置 [conditional]。"""
    pass


# 向后兼容：部分 task 使用此类型注解
NMPAWorkerConfig = NMPAWorkerConfigBase

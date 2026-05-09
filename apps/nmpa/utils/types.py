"""NMPA 模块类型定义。

各 worker 配置类均继承 NMPAConfig + BrowserConfig + DatabaseConfig，
由 config 加载时合并 [nmpa]、[browser]、[database] 及 section 自身参数。
类型名与 ``apps/nmpa/workers`` 下目录名（去掉数字前缀）对齐，如 ``1_accept`` -> ``AcceptConfig``。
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
class AcceptConfig(NMPAWorkerConfigBase):
    """受理品种目录抓取配置 ``[accept]``（worker 目录 ``1_accept``）。"""

    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class AcceptReviewConfig(NMPAWorkerConfigBase):
    """审评进度配置 ``[accept_review]``（worker 目录 ``2_accept_review``）。"""

    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class ReviewNewConfig(NMPAWorkerConfigBase):
    """新报品种公示配置 ``[review_new]``（worker 目录 ``3_review_new``）。"""
    pass


@dataclass
class ReviewSupplementConfig(NMPAWorkerConfigBase):
    """补充申请公示配置 ``[review_supplement]``（worker 目录 ``4_review_supplement``）。"""
    pass


@dataclass
class ReviewDirectConfig(NMPAWorkerConfigBase):
    """直接审批公示配置 ``[review_direct]``（worker 目录 ``5_review_direct``）。"""
    pass


@dataclass
class ConsultationConfig(NMPAWorkerConfigBase):
    """沟通交流配置 ``[consultation]``（worker 目录 ``6_consultation``）。"""
    pass


@dataclass
class PriorityConfig(NMPAWorkerConfigBase):
    """优先审评配置 ``[priority]``（worker 目录 ``7_priority``）。"""
    pass


@dataclass
class BreakthroughConfig(NMPAWorkerConfigBase):
    """突破性治疗配置 ``[breakthrough]``（worker 目录 ``8_breakthrough``）。"""
    pass


@dataclass
class ProblemConfig(NMPAWorkerConfigBase):
    """共性问题公示配置 ``[problem]``（worker 目录 ``9_problem``）。"""
    pass


@dataclass
class DefaultConfig(NMPAWorkerConfigBase):
    """临床试验默示许可配置 ``[implicit]``（worker 目录 ``10_default`` 或 ``16_implicit``）。"""
    pass


@dataclass
class MarketConfig(NMPAWorkerConfigBase):
    """上市药品配置 ``[market]``（worker 目录 ``11_market``）。"""
    pass


@dataclass
class MaterialApiConfig(NMPAWorkerConfigBase):
    """原料药登记配置 ``[material_api]``（worker 目录 ``12_material_api``）。"""
    pass


@dataclass
class MaterialExcipientConfig(NMPAWorkerConfigBase):
    """药用辅料登记配置 ``[material_certificate]``（worker 目录 ``13_material_excipient``）。"""
    pass


@dataclass
class MaterialPackagingConfig(NMPAWorkerConfigBase):
    """药包材登记配置 ``[material_package]``（worker 目录 ``14_material_packaging``）。"""
    pass


@dataclass
class DrugConfig(NMPAWorkerConfigBase):
    """药品目录配置 ``[drug]``（worker 目录 ``15_drug``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1
    #: 详情页 HTML 保存目录（步骤 7 落盘；步骤 9 解析入库）
    save_dir: str = ""


@dataclass
class ConditionalConfig(NMPAWorkerConfigBase):
    """附条件批准品种配置 ``[conditional]``（worker 目录 ``15_conditional``）。"""
    pass


# 向后兼容：部分 task 使用此类型注解
NMPAWorkerConfig = NMPAWorkerConfigBase

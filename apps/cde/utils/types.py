"""NMPA 模块类型定义。

各 worker 配置类均继承 NMPAConfig + BrowserConfig + DatabaseConfig，
由 config 加载时合并 [nmpa]、[browser]、[database] 及 section 自身参数。
公示类 ``review_*`` 继承不含 ``thread_count`` 的 `NMPAWorkerConfigBase`，其余继承 `NMPAWorkerThreadedConfig`。
类型名与 ``apps/cde/workers`` 下目录名（去掉数字前缀）对齐，如 ``1_accept`` -> ``AcceptConfig``。
"""

from dataclasses import dataclass

from common.browser import BrowserConfig
from common.database import DatabaseConfig

#: ``review_new`` / ``review_supplement`` / ``review_direct`` 配置节不含 ``thread_count`` 时 run 使用的默认线程数
REVIEW_PUBLIC_DEFAULT_THREAD_COUNT = 5


@dataclass
class NMPAConfig:
    """NMPA 公共配置 [nmpa]。"""

    # TODO: 按业务补充字段
    pass


@dataclass
class NMPAWorkerConfigBase(NMPAConfig, BrowserConfig, DatabaseConfig):
    """Worker 配置基类：合并 [nmpa] + [browser] + [database] + section 公共字段。

    不含 ``thread_count`` 的 worker（如 ``review_new`` / ``review_supplement`` / ``review_direct``）
    仅继承本类；其余 worker 继承 `NMPAWorkerThreadedConfig`。
    """

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    target_url: str = ""


@dataclass
class NMPAWorkerThreadedConfig(NMPAWorkerConfigBase):
    """带 ``thread_count`` 的 worker 基类（配置节可读 ``thread_count``）。"""

    thread_count: int = 5


@dataclass
class AcceptConfig(NMPAWorkerThreadedConfig):
    """受理品种目录抓取配置 ``[accept]``（worker 目录 ``1_accept``）。"""

    year_range: str = ""
    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class AcceptReviewConfig(NMPAWorkerThreadedConfig):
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
class ConsultationConfig(NMPAWorkerThreadedConfig):
    """沟通交流配置 ``[consultation]``（worker 目录 ``6_consultation``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class PriorityConfig(NMPAWorkerThreadedConfig):
    """优先审评配置 ``[priority]``（worker 目录 ``7_priority``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class BreakthroughConfig(NMPAWorkerThreadedConfig):
    """突破性治疗配置 ``[breakthrough]``（worker 目录 ``8_breakthrough``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class ProblemConfig(NMPAWorkerThreadedConfig):
    """共性问题公示配置 ``[problem]``（worker 目录 ``9_problem``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class DefaultConfig(NMPAWorkerThreadedConfig):
    """临床试验默示许可配置 ``[implicit]``（worker 目录 ``10_default`` 或 ``16_implicit``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class MarketConfig(NMPAWorkerThreadedConfig):
    """上市药品配置 ``[market]``（worker 目录 ``11_market``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class MaterialApiConfig(NMPAWorkerThreadedConfig):
    """原料药登记配置 ``[material_api]``（worker 目录 ``12_material_api``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class MaterialCertificateConfig(NMPAWorkerThreadedConfig):
    """药用辅料登记配置 ``[material_certificate]``（worker 目录 ``13_material_certificate``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1


@dataclass
class MaterialPackageConfig(NMPAWorkerThreadedConfig):
    """药包材登记配置 ``[material_package]``（worker 目录 ``14_material_package``）。"""
    pass


# 向后兼容旧类型名（与历史 task / 外部引用一致）
MaterialExcipientConfig = MaterialCertificateConfig
MaterialPackagingConfig = MaterialPackageConfig


@dataclass
class ChemicalDrugConfig(NMPAWorkerThreadedConfig):
    """中国上市化学药品目录配置 ``[chemical_drug]``（worker 目录 ``15_chemical_drug``）。"""

    max_browser_restarts: int = 5
    max_pages: int = -1
    #: 详情页 HTML 保存目录（步骤 7 落盘；步骤 9 解析入库）
    save_dir: str = ""


@dataclass
class ConditionalConfig(NMPAWorkerThreadedConfig):
    """附条件批准品种配置 ``[conditional]``（worker 目录 ``15_conditional``）。"""
    pass


# 向后兼容：部分 task 使用此类型注解（含 thread_count）
NMPAWorkerConfig = NMPAWorkerThreadedConfig

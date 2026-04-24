"""研究者模块类型定义: 仅包含 config.ini 各节点自身参数.

[database] 通过公共 DatabaseConfig 复用, 在加载配置时合并.
"""

from dataclasses import dataclass

from common.database import DatabaseConfig


@dataclass
class InvestigatorConfig:
    """研究者公共配置 [investigator]."""

    cde_db_path: str = ""
    cfdi_db_path: str = ""
    ctr_db_path: str = ""


@dataclass
class StandardConfig(InvestigatorConfig, DatabaseConfig):
    """标准研究者配置 [standard] + [investigator] + [database]."""

    name: str = "标准研究者信息基础数据"
    log_filename: str = "investigator.standard.log"
    enabled: bool = True


@dataclass
class CDEConfig(InvestigatorConfig, DatabaseConfig):
    """CDE 研究者配置 [cde] + [investigator] + [database]."""

    name: str = "CDE数据研究者信息清理与映射"
    log_filename: str = "investigator.cde.log"
    enabled: bool = True
    thread_count: int = 20


@dataclass
class CTRConfig(InvestigatorConfig, DatabaseConfig):
    """CTR 研究者配置 [ctr] + [investigator] + [database]."""

    name: str = "CTR数据研究者信息清理与映射"
    log_filename: str = "investigator.ctr.log"
    enabled: bool = True
    thread_count: int = 20


@dataclass
class WorkerConfig(InvestigatorConfig, DatabaseConfig):
    """串行 worker 配置（无并发线程参数）。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


@dataclass
class ThreadWorkerConfig(WorkerConfig):
    """并发 worker 配置（含线程数）。"""

    thread_count: int = 20

"""synchronize 应用：各 worker 配置数据类型。

说明：
- ``SynchronizeDatabaseConfig`` 对应 ``config.ini`` 的 ``[database]``（Web MySQL 与各爬虫 SQLite 路径等）。
- ``SynRegionWorkerConfig``、``SynCFDIWorkerConfig``、``SynTrialsWorkerConfig``、``SynCDEWorkerConfig``、
  ``SynCHICTRWorkerConfig`` 均在 **继承** ``SynchronizeDatabaseConfig`` 字段的基础上，附加各自 ``[syn_*]``
  节点字段（与 apps/institution、apps/region 的 utils.types 分层方式一致）。
- 命名约定：缩略语 **CFDI**、**CDE**、**CHICTR** 在类名中保持全大写，便于与 config 节名及业务简称对齐。

与 worker 结构约定（见仓库 ``.cursor/skills/trials-spider-workers-structure/SKILL.md``）：
- 配置对象仅描述数据；具体加载与日志打印在 ``utils.config`` 的各 ``load_syn_*_worker_config`` 中完成，
  不在 ``run.py`` 内重复解析 ``ConfigParser`` 字段。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SynchronizeDatabaseConfig:
    """``[database]`` 节点：Web MySQL 与各爬虫 SQLite 路径及连接行为。"""

    web_db_host: str
    web_db_port: int
    web_db_user: str
    web_db_password: str
    web_db_database: str
    cde_database_path: str
    cfdi_database_path: str
    ctr_database_path: str
    region_database_path: str
    trials_database_path: str
    nmpa_database_path: str | None
    create_if_not_exists: bool
    use_wal_mode: bool
    busy_timeout_ms: int


@dataclass(frozen=True)
class SynRegionWorkerConfig(SynchronizeDatabaseConfig):
    """``[syn_region]`` 与 ``[database]`` 合并后的配置。"""

    section: str
    display_name: str
    enabled: bool
    thread_count: int
    log_filename: str | None


@dataclass(frozen=True)
class SynCFDIWorkerConfig(SynchronizeDatabaseConfig):
    """``[syn_cfdi]`` 与 ``[database]`` 合并后的配置。"""

    section: str
    display_name: str
    enabled: bool
    thread_count: int
    log_filename: str | None


@dataclass(frozen=True)
class SynTrialsWorkerConfig(SynchronizeDatabaseConfig):
    """``[syn_trials]`` 与 ``[database]`` 合并后的配置。"""

    section: str
    display_name: str
    enabled: bool
    thread_count: int
    log_filename: str | None


@dataclass(frozen=True)
class SynCDEWorkerConfig(SynchronizeDatabaseConfig):
    """``[syn_cde]`` 与 ``[database]`` 合并后的配置。"""

    section: str
    display_name: str
    enabled: bool
    thread_count: int
    log_filename: str | None


@dataclass(frozen=True)
class SynCHICTRWorkerConfig(SynchronizeDatabaseConfig):
    """``[syn_chictr]`` 与 ``[database]`` 合并后的配置。"""

    section: str
    display_name: str
    enabled: bool
    thread_count: int
    log_filename: str | None

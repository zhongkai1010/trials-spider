"""synchronize 配置加载：从 config.ini 各节点加载参数，返回对应配置类。

与 ``apps/institution/utils/config.py``、``apps/region/utils/config.py`` 一致的做法：
- 每个 worker 对应 **独立** 的 ``load_syn_<name>_worker_config``，在函数内完成 ``**asdict(db_cfg)`` 与
  本 section 字段合并，返回前可按需打印（见各函数内 ``logger`` 分支）。
- **不** 使用 ``TypeVar``、联合类型分发表或「按 section 字符串动态加载」的集中入口，避免与上述应用
  的 utils 风格分叉。

与 ``.cursor/skills/trials-spider-workers-structure/SKILL.md`` 的对应关系：
- 各 worker 使用 **独立** 配置加载函数（本模块），不在 ``run.py`` 内散落 ``config.get``；
- 合并后的类型定义在 ``utils.types``，本模块只负责解析与可选日志。
"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Any, Dict, Optional

from .types import (
    SynCDEWorkerConfig,
    SynCFDIWorkerConfig,
    SynCHICTRWorkerConfig,
    SynchronizeDatabaseConfig,
    SynRegionWorkerConfig,
    SynTrialsWorkerConfig,
)


def load_synchronize_database_config(config: ConfigParser) -> SynchronizeDatabaseConfig:
    """从 ``[database]`` 解析 Web MySQL 与爬虫 SQLite 等字段。

    Args:
        config: 已加载的 ``ConfigParser``（须含 ``database`` 节）。

    Returns:
        ``SynchronizeDatabaseConfig`` 实例。

    Raises:
        KeyError: 缺少 ``database`` 节时抛出。
    """
    if not config.has_section("database"):
        raise KeyError("config.ini 缺少 [database] 节")

    c = config["database"]
    nmpa_raw = c.get("nmpa_database_path", fallback="").strip()
    return SynchronizeDatabaseConfig(
        web_db_host=c.get("web_db_host", fallback="127.0.0.1").strip() or "127.0.0.1",
        web_db_port=int(c.get("web_db_port", fallback="33061")),
        web_db_user=c.get("web_db_user", fallback="root").strip() or "root",
        web_db_password=c.get("web_db_password", fallback="").strip(),
        web_db_database=c.get("web_db_database", fallback="trials-web-api").strip() or "trials-web-api",
        cde_database_path=c.get("cde_database_path", fallback="").strip(),
        cfdi_database_path=c.get("cfdi_database_path", fallback="").strip(),
        ctr_database_path=c.get("ctr_database_path", fallback="").strip(),
        region_database_path=c.get("region_database_path", fallback="").strip(),
        trials_database_path=c.get("trials_database_path", fallback="").strip(),
        nmpa_database_path=nmpa_raw or None,
        create_if_not_exists=c.getboolean("create_if_not_exists", fallback=False),
        use_wal_mode=c.getboolean("use_wal_mode", fallback=True),
        busy_timeout_ms=int(c.get("busy_timeout_ms", fallback="60000")),
    )


def _worker_tail(config: ConfigParser, section: str) -> Dict[str, Any]:
    """解析 ``[syn_*]`` 中与各 worker 共用的字段。

    Args:
        config: 已加载的 ``ConfigParser``（须含对应 ``syn_*`` 节）。
        section: 节名，例如 ``syn_region``。

    Returns:
        供 ``Syn*WorkerConfig`` 构造函数使用的关键字参数字典。
    """
    raw_log = config.get(section, "log_filename", fallback="").strip()
    return {
        "section": section,
        "display_name": (config.get(section, "name", fallback=section) or section).strip() or section,
        "enabled": config.getboolean(section, "enabled", fallback=False),
        "thread_count": max(1, config.getint(section, "thread_count", fallback=4)),
        "log_filename": raw_log or None,
    }


def _log_merged_syn_worker(
    cfg: (
        SynCDEWorkerConfig
        | SynCFDIWorkerConfig
        | SynCHICTRWorkerConfig
        | SynRegionWorkerConfig
        | SynTrialsWorkerConfig
    ),
    logger: logging.Logger,
) -> None:
    """对已合并的 dataclass 配置做 ``asdict`` 键序打印；``web_db_password`` 脱敏。

    Args:
        cfg: 任一 ``Syn*WorkerConfig`` 合并结果。
        logger: 用于逐键输出的 logger。
    """
    data = asdict(cfg)
    for key in sorted(data.keys()):
        val = data[key]
        if key == "web_db_password" and val:
            val = "***"
        logger.info("  %s: %s", key, val)


def load_syn_region_worker_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SynRegionWorkerConfig:
    """加载 ``[syn_region]`` 与 ``[database]`` 合并后的配置。

    Args:
        config: 已加载的 ``ConfigParser``。
        logger: 非空时对合并结果逐键打印（``web_db_password`` 脱敏）。

    Returns:
        ``SynRegionWorkerConfig`` 实例。
    """
    db_cfg = load_synchronize_database_config(config)
    cfg = SynRegionWorkerConfig(**asdict(db_cfg), **_worker_tail(config, "syn_region"))
    if logger:
        _log_merged_syn_worker(cfg, logger)
    return cfg


def load_syn_cfdi_worker_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SynCFDIWorkerConfig:
    """加载 ``[syn_cfdi]`` 与 ``[database]`` 合并后的配置。

    Args:
        config: 已加载的 ``ConfigParser``。
        logger: 非空时对合并结果逐键打印（``web_db_password`` 脱敏）。

    Returns:
        ``SynCFDIWorkerConfig`` 实例。
    """
    db_cfg = load_synchronize_database_config(config)
    cfg = SynCFDIWorkerConfig(**asdict(db_cfg), **_worker_tail(config, "syn_cfdi"))
    if logger:
        _log_merged_syn_worker(cfg, logger)
    return cfg


def load_syn_trials_worker_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SynTrialsWorkerConfig:
    """加载 ``[syn_trials]`` 与 ``[database]`` 合并后的配置。

    Args:
        config: 已加载的 ``ConfigParser``。
        logger: 非空时对合并结果逐键打印（``web_db_password`` 脱敏）。

    Returns:
        ``SynTrialsWorkerConfig`` 实例。
    """
    db_cfg = load_synchronize_database_config(config)
    cfg = SynTrialsWorkerConfig(**asdict(db_cfg), **_worker_tail(config, "syn_trials"))
    if logger:
        _log_merged_syn_worker(cfg, logger)
    return cfg


def load_syn_cde_worker_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SynCDEWorkerConfig:
    """加载 ``[syn_cde]`` 与 ``[database]`` 合并后的配置。

    Args:
        config: 已加载的 ``ConfigParser``。
        logger: 非空时对合并结果逐键打印（``web_db_password`` 脱敏）。

    Returns:
        ``SynCDEWorkerConfig`` 实例。
    """
    db_cfg = load_synchronize_database_config(config)
    cfg = SynCDEWorkerConfig(**asdict(db_cfg), **_worker_tail(config, "syn_cde"))
    if logger:
        _log_merged_syn_worker(cfg, logger)
    return cfg


def load_syn_chictr_worker_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SynCHICTRWorkerConfig:
    """加载 ``[syn_chictr]`` 与 ``[database]`` 合并后的配置。

    Args:
        config: 已加载的 ``ConfigParser``。
        logger: 非空时对合并结果逐键打印（``web_db_password`` 脱敏）。

    Returns:
        ``SynCHICTRWorkerConfig`` 实例。
    """
    db_cfg = load_synchronize_database_config(config)
    cfg = SynCHICTRWorkerConfig(**asdict(db_cfg), **_worker_tail(config, "syn_chictr"))
    if logger:
        _log_merged_syn_worker(cfg, logger)
    return cfg

"""研究者配置加载: 仅加载 config.ini 各节点自身参数, 返回对应配置类.

[database] 复用 common.database.load_database_config.
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.database import load_database_config

from .types import CDEConfig, CTRConfig, InvestigatorConfig, StandardConfig


def load_investigator_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InvestigatorConfig:
    """从 ConfigParser 加载 [investigator] 配置.

    Args:
        config: 配置对象.
        logger: 可选日志器, 传入时打印配置明细.

    Returns:
        InvestigatorConfig: 研究者公共配置对象.
    """
    cde_db_path = config.get("investigator", "cde_db_path", fallback="")
    cfdi_db_path = config.get("investigator", "cfdi_db_path", fallback="")
    ctr_db_path = config.get("investigator", "ctr_db_path", fallback="")

    investigator_config = InvestigatorConfig(
        cde_db_path=cde_db_path,
        cfdi_db_path=cfdi_db_path,
        ctr_db_path=ctr_db_path,
    )
    if logger:
        logger.info("  CDE数据库路径: %s", investigator_config.cde_db_path)
        logger.info("  CFDI数据库路径: %s", investigator_config.cfdi_db_path)
        logger.info("  CTR数据库路径: %s", investigator_config.ctr_db_path)
    return investigator_config


def load_standard_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> StandardConfig:
    """从 ConfigParser 加载 [standard] + [investigator] + [database] 配置.

    Args:
        config: 配置对象.
        logger: 可选日志器, 传入时打印配置明细.

    Returns:
        StandardConfig: 标准研究者任务配置.
    """
    investigator_cfg = load_investigator_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("standard", "name", fallback="标准研究者信息基础数据")
    log_filename = config.get("standard", "log_filename", fallback="investigator.standard.log")
    enabled = config.getboolean("standard", "enabled", fallback=True)

    standard_config = StandardConfig(
        **asdict(investigator_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
    )
    if logger:
        logger.info("  任务名称: %s", standard_config.name)
        logger.info("  日志文件名: %s", standard_config.log_filename)
        logger.info("  启用状态: %s", standard_config.enabled)
    return standard_config


def load_cde_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CDEConfig:
    """从 ConfigParser 加载 [cde] + [investigator] + [database] 配置.

    Args:
        config: 配置对象.
        logger: 可选日志器, 传入时打印配置明细.

    Returns:
        CDEConfig: CDE 研究者任务配置.
    """
    investigator_cfg = load_investigator_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cde", "name", fallback="CDE数据研究者信息清理与映射")
    log_filename = config.get("cde", "log_filename", fallback="investigator.cde.log")
    enabled = config.getboolean("cde", "enabled", fallback=True)
    thread_count = max(1, config.getint("cde", "thread_count", fallback=20))

    cde_config = CDEConfig(
        **asdict(investigator_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cde_config.name)
        logger.info("  日志文件名: %s", cde_config.log_filename)
        logger.info("  启用状态: %s", cde_config.enabled)
        logger.info("  并发线程数: %d", cde_config.thread_count)
    return cde_config


def load_ctr_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CTRConfig:
    """从 ConfigParser 加载 [ctr] + [investigator] + [database] 配置.

    Args:
        config: 配置对象.
        logger: 可选日志器, 传入时打印配置明细.

    Returns:
        CTRConfig: CTR 研究者任务配置.
    """
    investigator_cfg = load_investigator_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("ctr", "name", fallback="CTR数据研究者信息清理与映射")
    log_filename = config.get("ctr", "log_filename", fallback="investigator.ctr.log")
    enabled = config.getboolean("ctr", "enabled", fallback=True)
    thread_count = max(1, config.getint("ctr", "thread_count", fallback=20))

    ctr_config = CTRConfig(
        **asdict(investigator_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", ctr_config.name)
        logger.info("  日志文件名: %s", ctr_config.log_filename)
        logger.info("  启用状态: %s", ctr_config.enabled)
        logger.info("  并发线程数: %d", ctr_config.thread_count)
    return ctr_config

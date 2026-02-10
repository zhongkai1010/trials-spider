"""机构名称清理与映射配置加载: 仅加载 config.ini 各节点自身参数, 返回对应配置类.

[database] 复用 common.database.load_database_config; 各 worker 使用 load_xxx_config 加载
本 section + [institution] + [database] 等, 返回前可打印配置.
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.database import load_database_config

from .types import CDEConfig, CIDFConfig, CleansingConfig, CTRConfig, InstitutionConfig


def load_institution_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InstitutionConfig:
    """从 ConfigParser 加载 [institution] 配置."""
    cde_db_path = config.get("institution", "cde_db_path", fallback="")
    cfdi_db_path = config.get("institution", "cfdi_db_path", fallback="")
    ctr_db_path = config.get("institution", "ctr_db_path", fallback="")
    if logger:
        logger.info("  CDE数据库路径: %s", cde_db_path)
        logger.info("  CFDI数据库路径: %s", cfdi_db_path)
        logger.info("  CTR数据库路径: %s", ctr_db_path)
    return InstitutionConfig(cde_db_path=cde_db_path, cfdi_db_path=cfdi_db_path, ctr_db_path=ctr_db_path)


def load_cde_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CDEConfig:
    """从 ConfigParser 加载 [cde] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cde", "name", fallback="CDE数据机构名称清理与映射")
    log_filename = config.get("cde", "log_filename", fallback="chictr_scraper.log")
    enabled = config.getboolean("cde", "enabled", fallback=True)
    thread_count = config.getint("cde", "thread_count", fallback=20)

    cde_config = CDEConfig(
        **asdict(institution_cfg),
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
    """从 ConfigParser 加载 [ctr] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)
    thread_count = config.getint("ctr", "thread_count", fallback=20)

    name = config.get("ctr", "name", fallback="CTR数据机构名称清理与映射")
    log_filename = config.get("ctr", "log_filename", fallback="ctr.log")
    enabled = config.getboolean("ctr", "enabled", fallback=True)
    thread_count = config.getint("ctr", "thread_count", fallback=20)

    ctr_config = CTRConfig(
        **asdict(institution_cfg),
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


def load_cidf_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CIDFConfig:
    """从 ConfigParser 加载 [cidf] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cidf", "name", fallback="CIDF数据机构名称清理与映射")
    log_filename = config.get("cidf", "log_filename", fallback="cidf.log")
    enabled = config.getboolean("cidf", "enabled", fallback=True)
    thread_count = config.getint("cidf", "thread_count", fallback=20)

    cidf_config = CIDFConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cidf_config.name)
        logger.info("  日志文件名: %s", cidf_config.log_filename)
        logger.info("  启用状态: %s", cidf_config.enabled)
        logger.info("  并发线程数: %d", cidf_config.thread_count)
    return cidf_config


def load_cn_eng_mixed_cleansing_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [cn_eng_mixed_cleansing] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_eng_mixed_cleansing", "name", fallback="中英混合名称清洗")
    log_filename = config.get(
        "cn_eng_mixed_cleansing", "log_filename", fallback="cn_eng_mixed_cleansing.log"
    )
    enabled = config.getboolean("cn_eng_mixed_cleansing", "enabled", fallback=True)
    thread_count = config.getint("cn_eng_mixed_cleansing", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_cn_pure_cleansing_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [cleansing] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_pure_cleansing", "name", fallback="纯中文机构名称清理与映射")
    log_filename = config.get("cn_pure_cleansing", "log_filename", fallback="cn_pure_cleansing.log")
    enabled = config.getboolean("cn_pure_cleansing", "enabled", fallback=True)
    thread_count = config.getint("cn_pure_cleansing", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config

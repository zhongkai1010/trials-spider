"""NMPA 配置加载：从 config.ini 各节点加载参数，返回对应配置类。

[database] 复用 common.database.load_database_config；
各 worker 使用 load_xxx_config 加载本 section + [nmpa] + [database] 等。
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.browser import load_browser_config
from common.database import load_database_config

from .types import AcceptedConfig, NMPAWorkerConfig, NMPAConfig


def load_nmpa_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> NMPAConfig:
    """从 ConfigParser 加载 [nmpa] 配置。"""
    # TODO: 按 [nmpa] 节点字段补充
    return NMPAConfig()


def load_accepted_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> AcceptedConfig:
    """从 ConfigParser 加载 [accepted] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("accepted", "name", fallback="采集受理品种目录")
    log_filename = config.get("accepted", "log_filename", fallback="nmpa_accepted.log")
    enabled = config.getboolean("accepted", "enabled", fallback=True)
    target_url = config.get("accepted", "target_url", fallback="")
    thread_count = config.getint("accepted", "thread_count", fallback=5)

    accepted_config = AcceptedConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        target_url=target_url,
        thread_count=max(1, thread_count),
    )
    if logger:
        logger.info("  任务名称: %s", accepted_config.name)
        logger.info("  日志文件名: %s", accepted_config.log_filename)
        logger.info("  启用状态: %s", accepted_config.enabled)
        logger.info("  目标网址: %s", accepted_config.target_url or "(未配置)")
    return accepted_config


def _load_worker_config(
    config: ConfigParser,
    section: str,
    name_fallback: str,
    logger: Optional[logging.Logger] = None,
) -> NMPAWorkerConfig:
    """通用 worker 配置加载。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get(section, "name", fallback=name_fallback)
    log_filename = config.get(section, "log_filename", fallback=f"nmpa_{section}.log")
    enabled = config.getboolean(section, "enabled", fallback=True)
    thread_count = config.getint(section, "thread_count", fallback=5)
    target_url = config.get(section, "target_url", fallback="")

    worker_config = NMPAWorkerConfig(
        **asdict(nmpa_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )
    if logger:
        logger.info("  任务名称: %s", worker_config.name)
        logger.info("  线程数: %d", worker_config.thread_count)
        logger.info("  目标网址: %s", worker_config.target_url or "(未配置)")
    return worker_config


def load_review_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> NMPAWorkerConfig:
    """加载 [review] 配置。"""
    return _load_worker_config(config, "review", "审评进度", logger)


def load_publicity_new_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [publicity_new] 配置。"""
    return _load_worker_config(config, "publicity_new", "新报品种公示", logger)


def load_publicity_supplement_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [publicity_supplement] 配置。"""
    return _load_worker_config(config, "publicity_supplement", "补充申请公示", logger)


def load_publicity_direct_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [publicity_direct] 配置。"""
    return _load_worker_config(config, "publicity_direct", "直接审批公示", logger)


def load_consultation_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [consultation] 配置。"""
    return _load_worker_config(config, "consultation", "沟通交流", logger)


def load_priority_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [priority] 配置。"""
    return _load_worker_config(config, "priority", "优先审评", logger)


def load_breakthrough_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [breakthrough] 配置。"""
    return _load_worker_config(config, "breakthrough", "突破性治疗", logger)


def load_implicit_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [implicit] 配置。"""
    return _load_worker_config(config, "implicit", "临床试验默示许可", logger)


def load_market_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [market] 配置。"""
    return _load_worker_config(config, "market", "采集上市药品信息", logger)


def load_material_api_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [material_api] 配置。"""
    return _load_worker_config(config, "material_api", "采集原料药登记数据", logger)


def load_material_certificate_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [material_certificate] 配置（药用辅料）。"""
    return _load_worker_config(config, "material_certificate", "采集药用辅料登记数据", logger)


def load_material_package_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [material_package] 配置（药包材）。"""
    return _load_worker_config(config, "material_package", "采集药包材登记数据", logger)


def load_drug_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [drug] 配置。"""
    return _load_worker_config(config, "drug", "药品目录级信息", logger)


def load_conditional_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> NMPAWorkerConfig:
    """加载 [conditional] 配置。"""
    return _load_worker_config(config, "conditional", "采集附条件批准品种", logger)

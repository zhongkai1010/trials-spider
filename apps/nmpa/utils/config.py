"""NMPA 配置加载：从 config.ini 各节点加载参数，返回对应配置类。

[database] 复用 common.database.load_database_config；
[browser] 复用 common.browser.load_browser_config；
各 worker 的 load_xxx_config 独立实现，便于后续按需扩展不同配置。
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.browser import load_browser_config
from common.database import load_database_config

from .types import (
    AcceptedConfig,
    BreakthroughConfig,
    ConditionalConfig,
    ConsultationConfig,
    DrugConfig,
    ImplicitConfig,
    MarketConfig,
    MaterialApiConfig,
    MaterialCertificateConfig,
    MaterialPackageConfig,
    NMPAConfig,
    PriorityConfig,
    ProblemConfig,
    PublicityDirectConfig,
    PublicityNewConfig,
    PublicitySupplementConfig,
    ReviewConfig,
)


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
    """加载 ``[accept]`` + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "accept"
    name = config.get(sec, "name", fallback="采集受理品种目录")
    log_filename = config.get(sec, "log_filename", fallback="nmpa_accepted.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")
    year_range = config.get(sec, "year_range", fallback="")
    max_browser_restarts = config.getint(sec, "max_browser_restarts", fallback=5)
    max_pages = config.getint(sec, "max_pages", fallback=-1)

    cfg = AcceptedConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        year_range=year_range,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  目标网址: %s", cfg.target_url or "(未配置)")
        logger.info("  年份范围: %s", cfg.year_range or "全部")
    return cfg


def load_review_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ReviewConfig:
    """加载 ``[accept_review]`` + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "accept_review"
    name = config.get(sec, "name", fallback="采集在审品种目录")
    log_filename = config.get(sec, "log_filename", fallback="nmpa_review.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")
    year_range = config.get(sec, "year_range", fallback="")
    max_browser_restarts = config.getint(sec, "max_browser_restarts", fallback=5)
    max_pages = config.getint(sec, "max_pages", fallback=-1)

    cfg = ReviewConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        year_range=year_range,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  目标网址: %s", cfg.target_url or "(未配置)")
    return cfg


def load_publicity_new_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> PublicityNewConfig:
    """加载 ``[review_new]`` + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "review_new"
    name = config.get(sec, "name", fallback="新报品种公示")
    log_filename = config.get(sec, "log_filename", fallback="nmpa_publicity_new.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")

    cfg = PublicityNewConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  目标网址: %s", cfg.target_url or "(未配置)")
    return cfg


def load_publicity_supplement_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> PublicitySupplementConfig:
    """加载 ``[review_supplement]`` + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "review_supplement"
    name = config.get(sec, "name", fallback="补充申请公示")
    log_filename = config.get(sec, "log_filename", fallback="nmpa_publicity_supplement.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")

    return PublicitySupplementConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_publicity_direct_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> PublicityDirectConfig:
    """加载 ``[review_direct]`` + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "review_direct"
    name = config.get(sec, "name", fallback="直接审批公示")
    log_filename = config.get(sec, "log_filename", fallback="nmpa_publicity_direct.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")

    return PublicityDirectConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_consultation_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ConsultationConfig:
    """加载 [consultation] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("consultation", "name", fallback="沟通交流")
    log_filename = config.get("consultation", "log_filename", fallback="nmpa_consultation.log")
    enabled = config.getboolean("consultation", "enabled", fallback=True)
    thread_count = config.getint("consultation", "thread_count", fallback=5)
    target_url = config.get("consultation", "target_url", fallback="")

    return ConsultationConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_priority_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> PriorityConfig:
    """加载 [priority] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("priority", "name", fallback="优先审评")
    log_filename = config.get("priority", "log_filename", fallback="nmpa_priority.log")
    enabled = config.getboolean("priority", "enabled", fallback=True)
    thread_count = config.getint("priority", "thread_count", fallback=5)
    target_url = config.get("priority", "target_url", fallback="")

    return PriorityConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_breakthrough_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> BreakthroughConfig:
    """加载 [breakthrough] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("breakthrough", "name", fallback="突破性治疗")
    log_filename = config.get("breakthrough", "log_filename", fallback="nmpa_breakthrough.log")
    enabled = config.getboolean("breakthrough", "enabled", fallback=True)
    thread_count = config.getint("breakthrough", "thread_count", fallback=5)
    target_url = config.get("breakthrough", "target_url", fallback="")

    return BreakthroughConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_problem_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ProblemConfig:
    """加载 [problem] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("problem", "name", fallback="采集共性问题公示")
    log_filename = config.get("problem", "log_filename", fallback="nmpa_problem.log")
    enabled = config.getboolean("problem", "enabled", fallback=True)
    thread_count = config.getint("problem", "thread_count", fallback=5)
    target_url = config.get("problem", "target_url", fallback="")

    return ProblemConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_implicit_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ImplicitConfig:
    """加载 [implicit] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("implicit", "name", fallback="临床试验默示许可")
    log_filename = config.get("implicit", "log_filename", fallback="nmpa_implicit.log")
    enabled = config.getboolean("implicit", "enabled", fallback=True)
    thread_count = config.getint("implicit", "thread_count", fallback=5)
    target_url = config.get("implicit", "target_url", fallback="")

    return ImplicitConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_market_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> MarketConfig:
    """加载 [market] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("market", "name", fallback="采集上市药品信息")
    log_filename = config.get("market", "log_filename", fallback="nmpa_market.log")
    enabled = config.getboolean("market", "enabled", fallback=True)
    thread_count = config.getint("market", "thread_count", fallback=5)
    target_url = config.get("market", "target_url", fallback="")

    return MarketConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_material_api_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> MaterialApiConfig:
    """加载 [material_api] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("material_api", "name", fallback="采集原料药登记数据")
    log_filename = config.get("material_api", "log_filename", fallback="nmpa_material_api.log")
    enabled = config.getboolean("material_api", "enabled", fallback=True)
    thread_count = config.getint("material_api", "thread_count", fallback=5)
    target_url = config.get("material_api", "target_url", fallback="")

    return MaterialApiConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_material_certificate_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> MaterialCertificateConfig:
    """加载 [material_certificate] + [nmpa] + [browser] + [database] 配置（药用辅料）。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("material_certificate", "name", fallback="采集药用辅料登记数据")
    log_filename = config.get("material_certificate", "log_filename", fallback="nmpa_material_certificate.log")
    enabled = config.getboolean("material_certificate", "enabled", fallback=True)
    thread_count = config.getint("material_certificate", "thread_count", fallback=5)
    target_url = config.get("material_certificate", "target_url", fallback="")

    return MaterialCertificateConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_material_package_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> MaterialPackageConfig:
    """加载 [material_package] + [nmpa] + [browser] + [database] 配置（药包材）。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("material_package", "name", fallback="采集药包材登记数据")
    log_filename = config.get("material_package", "log_filename", fallback="nmpa_material_package.log")
    enabled = config.getboolean("material_package", "enabled", fallback=True)
    thread_count = config.getint("material_package", "thread_count", fallback=5)
    target_url = config.get("material_package", "target_url", fallback="")

    return MaterialPackageConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )


def load_drug_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> DrugConfig:
    """加载 [drug] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("drug", "name", fallback="药品目录级信息")
    log_filename = config.get("drug", "log_filename", fallback="nmpa_drug.log")
    enabled = config.getboolean("drug", "enabled", fallback=True)
    thread_count = config.getint("drug", "thread_count", fallback=5)
    target_url = config.get("drug", "target_url", fallback="")
    max_browser_restarts = config.getint("drug", "max_browser_restarts", fallback=5)
    max_pages = config.getint("drug", "max_pages", fallback=-1)
    save_dir = config.get("drug", "save_dir", fallback="").strip()

    cfg = DrugConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
        save_dir=save_dir,
    )
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  目标网址: %s", cfg.target_url or "(未配置)")
        logger.info("  详情 HTML 目录 (save_dir): %s", cfg.save_dir or "(未配置)")
    return cfg


def load_conditional_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ConditionalConfig:
    """加载 [conditional] + [nmpa] + [browser] + [database] 配置。"""
    nmpa_cfg = load_nmpa_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("conditional", "name", fallback="采集附条件批准品种")
    log_filename = config.get("conditional", "log_filename", fallback="nmpa_conditional.log")
    enabled = config.getboolean("conditional", "enabled", fallback=True)
    thread_count = config.getint("conditional", "thread_count", fallback=5)
    target_url = config.get("conditional", "target_url", fallback="")

    return ConditionalConfig(
        **asdict(nmpa_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
    )

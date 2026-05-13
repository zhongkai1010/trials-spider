"""CDE 配置加载：从 config.ini 各节点加载参数，返回对应配置类。

[database] 复用 common.database.load_database_config；
[browser] 复用 common.browser.load_browser_config；
各 worker 的 ``load_<目录后缀>_config`` 独立实现（与 ``workers`` 目录名对齐），便于后续按需扩展不同配置。
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.browser import load_browser_config
from common.database import load_database_config

from .types import (
    AcceptConfig,
    AcceptReviewConfig,
    BreakthroughConfig,
    CDEConfig,
    ChemicalDrugConfig,
    ConditionalConfig,
    ConsultationConfig,
    DefaultConfig,
    MarketConfig,
    MaterialApiConfig,
    MaterialCertificateConfig,
    MaterialPackageConfig,
    PriorityConfig,
    ProblemConfig,
    ReviewDirectConfig,
    ReviewNewConfig,
    ReviewSupplementConfig,
)


def load_cde_common_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CDEConfig:
    """从 ConfigParser 加载 ``[cde]`` 公共节（与各 worker 节合并）。"""
    # TODO: 按 [cde] 节点字段补充
    return CDEConfig()


def load_accept_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> AcceptConfig:
    """加载 ``[accept]`` + [cde] + [browser] + [database] 配置（worker ``1_accept``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "accept"
    name = config.get(sec, "name", fallback="采集受理品种目录")
    log_filename = config.get(sec, "log_filename", fallback="cde_accept.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")
    year_range = config.get(sec, "year_range", fallback="")
    max_browser_restarts = config.getint(sec, "max_browser_restarts", fallback=5)
    max_pages = config.getint(sec, "max_pages", fallback=-1)

    cfg = AcceptConfig(
        **asdict(cde_common_cfg),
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


def load_accept_review_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> AcceptReviewConfig:
    """加载 ``[accept_review]`` + [cde] + [browser] + [database] 配置（worker ``2_accept_review``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "accept_review"
    name = config.get(sec, "name", fallback="采集在审品种目录")
    log_filename = config.get(sec, "log_filename", fallback="cde_accept_review.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    thread_count = config.getint(sec, "thread_count", fallback=5)
    target_url = config.get(sec, "target_url", fallback="")
    year_range = config.get(sec, "year_range", fallback="")
    max_browser_restarts = config.getint(sec, "max_browser_restarts", fallback=5)
    max_pages = config.getint(sec, "max_pages", fallback=-1)

    cfg = AcceptReviewConfig(
        **asdict(cde_common_cfg),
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


def load_review_new_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> ReviewNewConfig:
    """加载 ``[review_new]`` + [cde] + [browser] + [database] 配置（worker ``3_review_new``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "review_new"
    name = config.get(sec, "name", fallback="新报品种公示")
    log_filename = config.get(sec, "log_filename", fallback="cde_review_new.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    target_url = config.get(sec, "target_url", fallback="")

    cfg = ReviewNewConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        target_url=target_url,
    )
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  目标网址: %s", cfg.target_url or "(未配置)")
    return cfg


def load_review_supplement_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> ReviewSupplementConfig:
    """加载 ``[review_supplement]`` + [cde] + [browser] + [database] 配置（worker ``4_review_supplement``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "review_supplement"
    name = config.get(sec, "name", fallback="补充申请公示")
    log_filename = config.get(sec, "log_filename", fallback="cde_review_supplement.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    target_url = config.get(sec, "target_url", fallback="")

    return ReviewSupplementConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        target_url=target_url,
    )


def load_review_direct_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> ReviewDirectConfig:
    """加载 ``[review_direct]`` + [cde] + [browser] + [database] 配置（worker ``5_review_direct``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    sec = "review_direct"
    name = config.get(sec, "name", fallback="直接审批公示")
    log_filename = config.get(sec, "log_filename", fallback="cde_review_direct.log")
    enabled = config.getboolean(sec, "enabled", fallback=True)
    target_url = config.get(sec, "target_url", fallback="")

    return ReviewDirectConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        target_url=target_url,
    )


def load_consultation_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ConsultationConfig:
    """加载 [consultation] + [cde] + [browser] + [database] 配置（worker ``6_consultation``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("consultation", "name", fallback="沟通交流")
    log_filename = config.get("consultation", "log_filename", fallback="cde_communication.log")
    enabled = config.getboolean("consultation", "enabled", fallback=True)
    thread_count = config.getint("consultation", "thread_count", fallback=5)
    target_url = config.get("consultation", "target_url", fallback="")
    max_browser_restarts = config.getint("consultation", "max_browser_restarts", fallback=5)
    max_pages = config.getint("consultation", "max_pages", fallback=-1)

    return ConsultationConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_priority_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> PriorityConfig:
    """加载 [priority] + [cde] + [browser] + [database] 配置（worker ``7_priority``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("priority", "name", fallback="优先审评")
    log_filename = config.get("priority", "log_filename", fallback="cde_priority.log")
    enabled = config.getboolean("priority", "enabled", fallback=True)
    thread_count = config.getint("priority", "thread_count", fallback=5)
    target_url = config.get("priority", "target_url", fallback="")
    max_browser_restarts = config.getint("priority", "max_browser_restarts", fallback=5)
    max_pages = config.getint("priority", "max_pages", fallback=-1)

    return PriorityConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_breakthrough_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> BreakthroughConfig:
    """加载 [breakthrough] + [cde] + [browser] + [database] 配置（worker ``8_breakthrough``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("breakthrough", "name", fallback="突破性治疗")
    log_filename = config.get("breakthrough", "log_filename", fallback="cde_breakthrough.log")
    enabled = config.getboolean("breakthrough", "enabled", fallback=True)
    thread_count = config.getint("breakthrough", "thread_count", fallback=5)
    target_url = config.get("breakthrough", "target_url", fallback="")
    max_browser_restarts = config.getint("breakthrough", "max_browser_restarts", fallback=5)
    max_pages = config.getint("breakthrough", "max_pages", fallback=-1)

    return BreakthroughConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_problem_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> ProblemConfig:
    """加载 [problem] + [cde] + [browser] + [database] 配置（worker ``9_problem``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("problem", "name", fallback="采集共性问题公示")
    log_filename = config.get("problem", "log_filename", fallback="cde_problem.log")
    enabled = config.getboolean("problem", "enabled", fallback=True)
    thread_count = config.getint("problem", "thread_count", fallback=5)
    target_url = config.get("problem", "target_url", fallback="")
    max_browser_restarts = config.getint("problem", "max_browser_restarts", fallback=5)
    max_pages = config.getint("problem", "max_pages", fallback=-1)

    return ProblemConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_default_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> DefaultConfig:
    """加载 ``[default]`` + ``[cde]`` + ``[browser]`` + ``[database]`` 配置（worker ``10_default``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("default", "name", fallback="临床试验默示许可")
    log_filename = config.get("default", "log_filename", fallback="cde_default.log")
    enabled = config.getboolean("default", "enabled", fallback=True)
    thread_count = config.getint("default", "thread_count", fallback=5)
    target_url = config.get("default", "target_url", fallback="")
    max_browser_restarts = config.getint("default", "max_browser_restarts", fallback=5)
    max_pages = config.getint("default", "max_pages", fallback=-1)

    return DefaultConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_market_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> MarketConfig:
    """加载 [market] + [cde] + [browser] + [database] 配置（worker ``11_market``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("market", "name", fallback="采集上市药品信息")
    log_filename = config.get("market", "log_filename", fallback="cde_market.log")
    enabled = config.getboolean("market", "enabled", fallback=True)
    thread_count = config.getint("market", "thread_count", fallback=5)
    target_url = config.get("market", "target_url", fallback="")
    max_browser_restarts = config.getint("market", "max_browser_restarts", fallback=5)
    max_pages = config.getint("market", "max_pages", fallback=-1)

    return MarketConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_material_api_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> MaterialApiConfig:
    """加载 [material_api] + [cde] + [browser] + [database] 配置（worker ``12_material_api``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("material_api", "name", fallback="采集原料药登记数据")
    log_filename = config.get("material_api", "log_filename", fallback="cde_material_api.log")
    enabled = config.getboolean("material_api", "enabled", fallback=True)
    thread_count = config.getint("material_api", "thread_count", fallback=5)
    target_url = config.get("material_api", "target_url", fallback="")
    max_browser_restarts = config.getint("material_api", "max_browser_restarts", fallback=5)
    max_pages = config.getint("material_api", "max_pages", fallback=-1)

    return MaterialApiConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_material_certificate_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> MaterialCertificateConfig:
    """加载 [material_certificate] + [cde] + [browser] + [database] 配置（worker ``13_material_certificate``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("material_certificate", "name", fallback="采集药用辅料登记数据")
    log_filename = config.get("material_certificate", "log_filename", fallback="cde_material_certificate.log")
    enabled = config.getboolean("material_certificate", "enabled", fallback=True)
    thread_count = config.getint("material_certificate", "thread_count", fallback=5)
    target_url = config.get("material_certificate", "target_url", fallback="")
    max_browser_restarts = config.getint("material_certificate", "max_browser_restarts", fallback=5)
    max_pages = config.getint("material_certificate", "max_pages", fallback=-1)

    return MaterialCertificateConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


def load_material_package_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> MaterialPackageConfig:
    """加载 [material_package] + [cde] + [browser] + [database] 配置（worker ``14_material_package``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("material_package", "name", fallback="采集药包材登记数据")
    log_filename = config.get("material_package", "log_filename", fallback="cde_material_package.log")
    enabled = config.getboolean("material_package", "enabled", fallback=True)
    thread_count = config.getint("material_package", "thread_count", fallback=5)
    target_url = config.get("material_package", "target_url", fallback="")
    max_browser_restarts = config.getint("material_package", "max_browser_restarts", fallback=5)
    max_pages = config.getint("material_package", "max_pages", fallback=-1)

    return MaterialPackageConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )


load_material_excipient_config = load_material_certificate_config
load_material_packaging_config = load_material_package_config


def load_chemical_drug_config(
    config: ConfigParser, logger: Optional[logging.Logger] = None
) -> ChemicalDrugConfig:
    """加载 [chemical_drug] + [cde] + [browser] + [database] 配置（worker ``15_chemical_drug``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("chemical_drug", "name", fallback="药品目录级信息")
    log_filename = config.get("chemical_drug", "log_filename", fallback="cde_chemical_drug.log")
    enabled = config.getboolean("chemical_drug", "enabled", fallback=True)
    thread_count = config.getint("chemical_drug", "thread_count", fallback=5)
    target_url = config.get("chemical_drug", "target_url", fallback="")
    max_browser_restarts = config.getint("chemical_drug", "max_browser_restarts", fallback=5)
    max_pages = config.getint("chemical_drug", "max_pages", fallback=-1)
    save_dir = config.get("chemical_drug", "save_dir", fallback="").strip()

    cfg = ChemicalDrugConfig(
        **asdict(cde_common_cfg),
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
    """加载 [conditional] + [cde] + [browser] + [database] 配置（worker ``16_conditional``）。"""
    cde_common_cfg = load_cde_common_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("conditional", "name", fallback="采集附条件批准品种")
    log_filename = config.get("conditional", "log_filename", fallback="cde_conditional.log")
    enabled = config.getboolean("conditional", "enabled", fallback=True)
    thread_count = config.getint("conditional", "thread_count", fallback=5)
    target_url = config.get("conditional", "target_url", fallback="")
    max_browser_restarts = config.getint("conditional", "max_browser_restarts", fallback=5)
    max_pages = config.getint("conditional", "max_pages", fallback=-1)

    return ConditionalConfig(
        **asdict(cde_common_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
        target_url=target_url,
        max_browser_restarts=max(1, max_browser_restarts),
        max_pages=max_pages,
    )

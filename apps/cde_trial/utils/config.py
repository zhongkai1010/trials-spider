"""CDE 配置加载：仅加载 config.ini 各节点自身参数，返回对应配置类；返回前可打印配置。

复用本模块 load_cde_config；[database] 复用 common.database.load_database_config；
[browser] 复用 common.browser.load_browser_config。合并基类配置时使用 asdict 展开，与 CFDI 一致。
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from common.browser import load_browser_config
from common.database import load_database_config

from .types import (
    ArchiveConfig,
    CDEConfig,
    CheckConfig,
    CompareConfig,
    DrugConfig,
    ErratumConfig,
    EthicsConfig,
    InstitutionConfig,
    InvestigatorConfig,
    MergeConfig,
    ParserConfig,
    ScraperConfig,
    SponsorConfig,
    StatisticsConfig,
    UnregisterConfig,
    UpdateConfig,
)


def load_cde_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CDEConfig:
    """从 ConfigParser 加载 [cde] 配置。"""
    target_url = config.get(
        "cde", "target_url", fallback="http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml"
    )
    download_dir = config.get("cde", "download_dir", fallback="D:/projects/trials-spider/data/cde")
    save_dir = config.get("cde", "save_dir", fallback="D:/药物临床试验登记与信息公示平台")
    status_file = config.get("cde", "status_file", fallback="status.json")
    cde_config = CDEConfig(
        target_url=target_url,
        download_dir=download_dir,
        save_dir=save_dir,
        status_file=status_file,
    )
    if logger:
        logger.info("  目标网址: %s", cde_config.target_url)
        logger.info("  下载目录: %s", cde_config.download_dir)
        logger.info("  保存目录: %s", cde_config.save_dir)
        logger.info("  状态文件: %s", cde_config.status_file)
    return cde_config


def load_scraper_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ScraperConfig:
    """从 ConfigParser 加载 [scraper] 配置，并聚合 [cde]/[database]/[browser]，返回一份完整 ScraperConfig。"""
    cde_cfg = load_cde_config(config, logger)
    db_cfg = load_database_config(config, logger)
    browser_cfg = load_browser_config(config, logger)

    name = config.get("scraper", "name", fallback="数据抓取")
    log_filename = config.get("scraper", "log_filename", fallback="cde_scraper.log")
    max_refresh_retries = config.getint("scraper", "max_refresh_retries", fallback=5)
    thread_count = config.getint("scraper", "thread_count", fallback=10)
    db_batch_size = max(1, config.getint("scraper", "db_batch_size", fallback=100))
    max_quantity = config.getint("scraper", "max_quantity", fallback=-1)

    cfg = ScraperConfig(
        **asdict(cde_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        max_refresh_retries=max_refresh_retries,
        thread_count=thread_count,
        db_batch_size=db_batch_size,
        max_quantity=max_quantity,
    )
    cfg.headless = browser_cfg.headless
    cfg.slow_mo = browser_cfg.slow_mo
    cfg.page_timeout = browser_cfg.page_timeout
    cfg.viewport_width = browser_cfg.viewport_width
    cfg.viewport_height = browser_cfg.viewport_height
    cfg.locale = browser_cfg.locale
    cfg.timezone = browser_cfg.timezone
    cfg.permissions = list(browser_cfg.permissions)
    cfg.os_platform = browser_cfg.os_platform
    cfg.browser_version = browser_cfg.browser_version
    cfg.user_agent = browser_cfg.user_agent
    cfg.geolocation = browser_cfg.geolocation
    cfg.ignore_https_errors = browser_cfg.ignore_https_errors
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  日志文件名: %s", cfg.log_filename)
        logger.info("  最大刷新重试次数: %d", cfg.max_refresh_retries)
        logger.info("  并发数: %d", cfg.thread_count)
        logger.info("  数据库批量提交条数: %d", cfg.db_batch_size)
        logger.info("  处理最大页数: %d（-1 表示动态获取）", cfg.max_quantity)

    return cfg


def load_update_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UpdateConfig:
    """从 ConfigParser 加载 [update] 配置，并聚合 [cde]/[browser]，返回一份完整 UpdateConfig。"""
    cde_cfg = load_cde_config(config, logger)
    browser_cfg = load_browser_config(config, logger)

    name = config.get("update", "name", fallback="滚动更新")
    log_filename = config.get("update", "log_filename", fallback="cde_update.log")
    max_quantity = config.getint("update", "max_quantity", fallback=8000)
    thread_count = max(1, config.getint("update", "thread_count", fallback=1))
    file_batch_size = max(1, config.getint("update", "file_batch_size", fallback=100))
    max_refresh_retries = config.getint("update", "max_refresh_retries", fallback=2)
    max_errors = config.getint("update", "max_errors", fallback=20)
    max_browser_restarts = config.getint("update", "max_browser_restarts", fallback=3)

    cfg = UpdateConfig(
        **asdict(cde_cfg),
        name=name,
        log_filename=log_filename,
        max_quantity=max_quantity,
        thread_count=thread_count,
        file_batch_size=file_batch_size,
        max_refresh_retries=max_refresh_retries,
        max_errors=max_errors,
        max_browser_restarts=max_browser_restarts,
    )
    cfg.headless = browser_cfg.headless
    cfg.slow_mo = browser_cfg.slow_mo
    cfg.page_timeout = browser_cfg.page_timeout
    cfg.viewport_width = browser_cfg.viewport_width
    cfg.viewport_height = browser_cfg.viewport_height
    cfg.locale = browser_cfg.locale
    cfg.timezone = browser_cfg.timezone
    cfg.permissions = list(browser_cfg.permissions)
    cfg.os_platform = browser_cfg.os_platform
    cfg.browser_version = browser_cfg.browser_version
    cfg.user_agent = browser_cfg.user_agent
    cfg.geolocation = browser_cfg.geolocation
    cfg.ignore_https_errors = browser_cfg.ignore_https_errors
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  日志文件名: %s", cfg.log_filename)
        logger.info("  最大记录数: %d", cfg.max_quantity)
        logger.info("  并发数: %d", cfg.thread_count)
        logger.info("  文件批量保存条数: %d", cfg.file_batch_size)
        logger.info("  最大刷新重试次数: %d", cfg.max_refresh_retries)
        logger.info("  最大错误数: %d", cfg.max_errors)
        logger.info("  浏览器重启次数: %d", cfg.max_browser_restarts)
    return cfg


def load_erratum_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ErratumConfig:
    """从 ConfigParser 加载 [erratum] 配置，并聚合 [cde]/[browser]，返回一份完整 ErratumConfig。"""
    cde_cfg = load_cde_config(config, logger)
    browser_cfg = load_browser_config(config, logger)

    name = config.get("erratum", "name", fallback="勘误处理")
    log_filename = config.get("erratum", "log_filename", fallback="cde_erratum.log")
    enabled = config.getboolean("erratum", "enabled", fallback=False)
    max_refresh_retries = config.getint("erratum", "max_refresh_retries", fallback=2)

    cfg = ErratumConfig(
        **asdict(cde_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        max_refresh_retries=max_refresh_retries,
    )
    cfg.headless = browser_cfg.headless
    cfg.slow_mo = browser_cfg.slow_mo
    cfg.page_timeout = browser_cfg.page_timeout
    cfg.viewport_width = browser_cfg.viewport_width
    cfg.viewport_height = browser_cfg.viewport_height
    cfg.locale = browser_cfg.locale
    cfg.timezone = browser_cfg.timezone
    cfg.permissions = list(browser_cfg.permissions)
    cfg.os_platform = browser_cfg.os_platform
    cfg.browser_version = browser_cfg.browser_version
    cfg.user_agent = browser_cfg.user_agent
    cfg.geolocation = browser_cfg.geolocation
    cfg.ignore_https_errors = browser_cfg.ignore_https_errors
    if logger:
        logger.info("  任务名称: %s", cfg.name)
        logger.info("  日志文件名: %s", cfg.log_filename)
        logger.info("  是否启用: %s", cfg.enabled)
    return cfg


def load_compare_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CompareConfig:
    """从 ConfigParser 加载 [compare] 配置，并聚合 [cde]/[database]。
    比较目录与已比较记录文件使用 [cde] 的 save_dir、status_file。"""
    cde_cfg = load_cde_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("compare", "name", fallback="数据对比")
    thread_count = max(1, config.getint("compare", "thread_count", fallback=1))
    batch_size = max(1, config.getint("compare", "batch_size", fallback=1000))

    cfg = CompareConfig(
        **asdict(cde_cfg),
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  每批主文件数: %d", cfg.batch_size)

    return cfg


def load_parser_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ParserConfig:
    """从 ConfigParser 加载 [parser] 配置，并聚合 [cde]/[database]。

    解析目录为 [cde] download_dir，忽略文件为 download_dir / ignore_file。
    """
    cde_cfg = load_cde_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("parser", "name", fallback="数据解析")
    thread_count = max(1, config.getint("parser", "thread_count", fallback=20))
    db_batch_size = max(1, config.getint("parser", "db_batch_size", fallback=100))
    file_batch_size = max(1, config.getint("parser", "file_batch_size", fallback=100))

    cfg = ParserConfig(
        **asdict(cde_cfg),
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        db_batch_size=db_batch_size,
        file_batch_size=file_batch_size,
    )
    if logger:
        logger.info("  解析目录: %s", cfg.download_dir)
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  数据库批量提交条数: %d", cfg.db_batch_size)
        logger.info("  文件批量处理条数: %d", cfg.file_batch_size)
    return cfg


def load_institution_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InstitutionConfig:
    """从 ConfigParser 加载 [institution] 配置，并聚合 [database]，返回一份完整 InstitutionConfig。"""
    db_cfg = load_database_config(config, logger)

    name = config.get("institution", "name", fallback="机构提取")
    thread_count = max(1, config.getint("institution", "thread_count", fallback=1))
    batch_size = max(1, config.getint("institution", "batch_size", fallback=100))

    cfg = InstitutionConfig(
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  批量提交条数: %d", cfg.batch_size)
    return cfg


def load_investigator_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InvestigatorConfig:
    """从 ConfigParser 加载 [investigator] 配置，并聚合 [database]，返回一份完整 InvestigatorConfig。"""
    db_cfg = load_database_config(config, logger)

    name = config.get("investigator", "name", fallback="研究者提取")
    thread_count = max(1, config.getint("investigator", "thread_count", fallback=1))
    batch_size = max(1, config.getint("investigator", "batch_size", fallback=100))

    cfg = InvestigatorConfig(
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  批量提交条数: %d", cfg.batch_size)
    return cfg


def load_sponsor_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SponsorConfig:
    """从 ConfigParser 加载 [sponsor] 配置，并聚合 [database]，返回一份完整 SponsorConfig。"""
    db_cfg = load_database_config(config, logger)

    name = config.get("sponsor", "name", fallback="申办方提取")
    thread_count = max(1, config.getint("sponsor", "thread_count", fallback=1))
    batch_size = max(1, config.getint("sponsor", "batch_size", fallback=100))

    cfg = SponsorConfig(
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  批量提交条数: %d", cfg.batch_size)
    return cfg


def load_drug_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> DrugConfig:
    """从 ConfigParser 加载 [drug] 配置，并聚合 [database]，返回一份完整 DrugConfig。"""
    db_cfg = load_database_config(config, logger)

    name = config.get("drug", "name", fallback="试验药物提取")
    thread_count = max(1, config.getint("drug", "thread_count", fallback=1))
    batch_size = max(1, config.getint("drug", "batch_size", fallback=100))

    cfg = DrugConfig(
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  批量提交条数: %d", cfg.batch_size)
    return cfg


def load_ethics_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> EthicsConfig:
    """从 ConfigParser 加载 [ethics] 配置，并聚合 [database]，返回一份完整 EthicsConfig。"""
    db_cfg = load_database_config(config, logger)

    name = config.get("ethics", "name", fallback="伦理委员会信息提取")
    thread_count = max(1, config.getint("ethics", "thread_count", fallback=1))
    batch_size = max(1, config.getint("ethics", "batch_size", fallback=100))

    cfg = EthicsConfig(
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  批量提交条数: %d", cfg.batch_size)
    return cfg


def load_statistics_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> StatisticsConfig:
    """从 ConfigParser 加载 [statistics] 配置，并聚合 [database]，返回一份完整 StatisticsConfig。"""
    db_cfg = load_database_config(config, logger)

    name = config.get("statistics", "name", fallback="统计指标计算")
    thread_count = max(1, config.getint("statistics", "thread_count", fallback=1))
    batch_size = max(1, config.getint("statistics", "batch_size", fallback=100))

    cfg = StatisticsConfig(
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
        batch_size=batch_size,
    )
    if logger:
        logger.info("  并发线程数: %d", cfg.thread_count)
        logger.info("  批量提交条数: %d", cfg.batch_size)
    return cfg


def load_check_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CheckConfig:
    """从 ConfigParser 加载 [check] 配置，并聚合 [cde]。检查目录与记录文件使用 [cde] 的 save_dir、status_file。"""
    cde_cfg = load_cde_config(config, logger)

    name = config.get("check", "name", fallback="文件完整性检查")
    thread_count = max(1, config.getint("check", "thread_count", fallback=10))

    check_config = CheckConfig(
        **asdict(cde_cfg),
        name=name,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  检查目录: %s", check_config.save_dir)
        logger.info("  并发线程数: %d", check_config.thread_count)
        logger.info("  检查记录文件: %s", check_config.status_file)
    return check_config


def load_archive_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ArchiveConfig:
    """从 ConfigParser 加载 [archive] 配置，并聚合 [cde]/[database]。下载/归档目录与状态文件使用 [cde]。"""
    cde_cfg = load_cde_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("archive", "name", fallback="数据归档")

    cfg = ArchiveConfig(
        **asdict(cde_cfg),
        **asdict(db_cfg),
        name=name,
    )
    if logger:
        logger.info("  下载目录: %s", cfg.download_dir)
        logger.info("  归档目录: %s", cfg.save_dir)
        logger.info("  状态文件: %s", cfg.status_file)
    return cfg


def load_unregister_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UnregisterConfig:
    """从 ConfigParser 加载 [unregister] 配置，并聚合 [cde]/[database]/[browser]。"""
    cde_cfg = load_cde_config(config, logger=None)
    db_cfg = load_database_config(config, logger)
    browser_cfg = load_browser_config(config, logger=None)

    name = config.get("unregister", "name", fallback="注销记录检测")
    thread_count = max(1, config.getint("unregister", "thread_count", fallback=20))

    cfg = UnregisterConfig(
        **asdict(cde_cfg),
        **asdict(db_cfg),
        name=name,
        thread_count=thread_count,
    )
    cfg.headless = browser_cfg.headless
    cfg.slow_mo = browser_cfg.slow_mo
    cfg.page_timeout = browser_cfg.page_timeout
    cfg.viewport_width = browser_cfg.viewport_width
    cfg.viewport_height = browser_cfg.viewport_height
    cfg.locale = browser_cfg.locale
    cfg.timezone = browser_cfg.timezone
    cfg.permissions = list(browser_cfg.permissions)
    cfg.os_platform = browser_cfg.os_platform
    cfg.browser_version = browser_cfg.browser_version
    cfg.user_agent = browser_cfg.user_agent
    cfg.geolocation = browser_cfg.geolocation
    cfg.ignore_https_errors = browser_cfg.ignore_https_errors
    if logger:
        logger.info("  比较目录: %s", cfg.save_dir)
        logger.info("  并发线程数: %d", cfg.thread_count)
    return cfg


def load_merge_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> MergeConfig:
    """从 ConfigParser 加载 [merge] 配置，并聚合 [cde]。合并目录使用 [cde] 的 save_dir。"""
    cde_cfg = load_cde_config(config, logger)

    name = config.get("merge", "name", fallback="文件合并")
    target_dir_str = config.get("merge", "target_dir", fallback="")
    target_dir = Path(target_dir_str) if target_dir_str else None

    merge_config = MergeConfig(
        **asdict(cde_cfg),
        name=name,
        target_dir=target_dir,
    )
    if logger:
        logger.info("  合并目录: %s", merge_config.save_dir)
        logger.info("  目标目录: %s", merge_config.target_dir)
    return merge_config

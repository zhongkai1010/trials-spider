"""ChiCTR 配置加载: 仅加载 config.ini 各节点自身参数, 返回对应配置类.

[database] 复用 common.database.load_database_config; 各 worker 使用 load_xxx_config 加载
本 section + [chictr] + [database] 等, 返回前可打印配置.
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.browser import load_browser_config
from common.database import load_database_config

from .types import (
    ArchiveConfig,
    ChangeDownloadConfig,
    ChangeParserConfig,
    ChangeScraperConfig,
    ChiCTRConfig,
    DownloadConfig,
    InstitutionConfig,
    InvestigatorConfig,
    ParserConfig,
    ScraperConfig,
    StatusCheckConfig,
)


def _parse_thread_count(
    config: ConfigParser,
    section: str,
    key: str = "thread_count",
    fallback: Optional[int] = None,
) -> Optional[int]:
    """解析 thread_count: None 或空表示自动, 否则为整数."""
    raw = config.get(section, key, fallback="None")
    if raw is None or str(raw).strip().lower() == "none":
        return fallback
    return max(1, int(raw))


def load_chictr_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ChiCTRConfig:
    """从 ConfigParser 加载 [chictr] 配置."""
    download_dir = config.get("chictr", "download_dir", fallback="")
    archive_dir = config.get("chictr", "archive_dir", fallback="")
    history_download_dir = config.get("chictr", "history_download_dir", fallback="")
    if logger:
        logger.info("  下载目录: %s", download_dir)
        logger.info("  归档目录: %s", archive_dir)
        logger.info("  历史版本下载目录: %s", history_download_dir)
    return ChiCTRConfig(download_dir=download_dir, archive_dir=archive_dir, history_download_dir=history_download_dir)


def load_scraper_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ScraperConfig:
    """从 ConfigParser 加载 [scraper] + [chictr] + [browser] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("scraper", "name", fallback="列表抓取")
    log_filename = config.get("scraper", "log_filename", fallback="chictr_scraper.log")
    enabled = config.getboolean("scraper", "enabled", fallback=True)
    exists_cumulative_count = config.getint("scraper", "exists_cumulative_count", fallback=-1)

    scraper_config = ScraperConfig(
        **asdict(chictr_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        exists_cumulative_count=exists_cumulative_count,
    )
    if logger:
        logger.info("  任务名称: %s", scraper_config.name)
        logger.info("  日志文件名: %s", scraper_config.log_filename)
        logger.info("  启用状态: %s", scraper_config.enabled)
        logger.info("  存在累计中断数: %d", exists_cumulative_count)
    return scraper_config


def load_download_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> DownloadConfig:
    """从 ConfigParser 加载 [download] + [chictr] + [browser] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("download", "name", fallback="详情页下载")
    log_filename = config.get("download", "log_filename", fallback="chictr_download.log")
    enabled = config.getboolean("download", "enabled", fallback=True)
    thread_count = config.getint("download", "thread_count", fallback=5)

    download_config = DownloadConfig(
        **asdict(chictr_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=max(1, thread_count),
    )
    if logger:
        logger.info("  任务名称: %s", download_config.name)
        logger.info("  日志文件名: %s", download_config.log_filename)
        logger.info("  启用状态: %s", download_config.enabled)
        logger.info("  线程数: %d", download_config.thread_count)
    return download_config


def load_parser_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ParserConfig:
    """从 ConfigParser 加载 [parser] + [chictr] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("parser", "name", fallback="详情页解析")
    log_filename = config.get("parser", "log_filename", fallback="chictr_parser.log")
    enabled = config.getboolean("parser", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "parser")

    parser_config = ParserConfig(
        **asdict(chictr_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", parser_config.name)
        logger.info("  日志文件名: %s", parser_config.log_filename)
        logger.info("  启用状态: %s", parser_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
    return parser_config


def load_institution_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InstitutionConfig:
    """从 ConfigParser 加载 [institution] + [chictr] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("institution", "name", fallback="机构信息解析")
    log_filename = config.get("institution", "log_filename", fallback="chictr_institution.log")
    enabled = config.getboolean("institution", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "institution")

    institution_config = InstitutionConfig(
        **asdict(chictr_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", institution_config.name)
        logger.info("  日志文件名: %s", institution_config.log_filename)
        logger.info("  启用状态: %s", institution_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
    return institution_config


def load_investigator_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InvestigatorConfig:
    """从 ConfigParser 加载 [investigator] + [chictr] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("investigator", "name", fallback="研究者信息解析")
    log_filename = config.get("investigator", "log_filename", fallback="chictr_investigator.log")
    enabled = config.getboolean("investigator", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "investigator")
    address_json_path = config.get("investigator", "address_json_path", fallback="")

    investigator_config = InvestigatorConfig(
        **asdict(chictr_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
        address_json_path=address_json_path,
    )
    if logger:
        logger.info("  任务名称: %s", investigator_config.name)
        logger.info("  日志文件名: %s", investigator_config.log_filename)
        logger.info("  启用状态: %s", investigator_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
        logger.info("  地址解析 JSON 文件路径: %s", investigator_config.address_json_path)
    return investigator_config


def load_archive_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ArchiveConfig:
    """从 ConfigParser 加载 [archive] + [chictr] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("archive", "name", fallback="文件归档")
    log_filename = config.get("archive", "log_filename", fallback="chictr_archive.log")
    enabled = config.getboolean("archive", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "archive")

    archive_config = ArchiveConfig(
        **asdict(chictr_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", archive_config.name)
        logger.info("  日志文件名: %s", archive_config.log_filename)
        logger.info("  启用状态: %s", archive_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
    return archive_config


def load_change_scraper_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ChangeScraperConfig:
    """从 ConfigParser 加载 [change_scraper] + [chictr] + [browser] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("change_scraper", "name", fallback="历史版本列表解析")
    log_filename = config.get("change_scraper", "log_filename", fallback="chictr_change_scraper.log")
    enabled = config.getboolean("change_scraper", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "change_scraper")
    max_count = config.getint("change_scraper", "max_count", fallback=-1)

    change_scraper_config = ChangeScraperConfig(
        **asdict(chictr_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
        max_count=max_count,
    )
    if logger:
        logger.info("  任务名称: %s", change_scraper_config.name)
        logger.info("  日志文件名: %s", change_scraper_config.log_filename)
        logger.info("  启用状态: %s", change_scraper_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
        logger.info("  最大处理数量: %d", max_count)
    return change_scraper_config


def load_change_download_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ChangeDownloadConfig:
    """从 ConfigParser 加载 [change_download] + [chictr] + [browser] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("change_download", "name", fallback="历史版本详情下载")
    log_filename = config.get("change_download", "log_filename", fallback="chictr_change_download.log")
    enabled = config.getboolean("change_download", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "change_download")

    change_download_config = ChangeDownloadConfig(
        **asdict(chictr_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", change_download_config.name)
        logger.info("  日志文件名: %s", change_download_config.log_filename)
        logger.info("  启用状态: %s", change_download_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
    return change_download_config


def load_change_parser_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ChangeParserConfig:
    """从 ConfigParser 加载 [change_parser] + [chictr] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("change_parser", "name", fallback="历史版本详情解析")
    log_filename = config.get("change_parser", "log_filename", fallback="chictr_change_parser.log")
    enabled = config.getboolean("change_parser", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "change_parser")

    change_parser_config = ChangeParserConfig(
        **asdict(chictr_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", change_parser_config.name)
        logger.info("  日志文件名: %s", change_parser_config.log_filename)
        logger.info("  启用状态: %s", change_parser_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
    return change_parser_config


def load_status_check_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> StatusCheckConfig:
    """从 ConfigParser 加载 [status_check] + [chictr] + [browser] + [database] 配置."""
    chictr_cfg = load_chictr_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("status_check", "name", fallback="试验状态检查")
    log_filename = config.get("status_check", "log_filename", fallback="chictr_status_check.log")
    enabled = config.getboolean("status_check", "enabled", fallback=True)
    thread_count = _parse_thread_count(config, "status_check")

    status_check_config = StatusCheckConfig(
        **asdict(chictr_cfg),
        **asdict(browser_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", status_check_config.name)
        logger.info("  日志文件名: %s", status_check_config.log_filename)
        logger.info("  启用状态: %s", status_check_config.enabled)
        logger.info("  线程数: %s", thread_count if thread_count is not None else "自动")
    return status_check_config

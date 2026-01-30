"""CDE 配置加载：仅加载 config.ini 各节点自身参数，返回对应配置类；返回前可打印配置。

公共配置 [database]/[browser]/[log] 由调用方按需读取。
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, Optional

from .types import (
    ArchiveConfig,
    CheckConfig,
    CompareConfig,
    ErratumConfig,
    InstitutionConfig,
    InvestigatorConfig,
    MergeConfig,
    ParserConfig,
    ScraperConfig,
    SponsorConfig,
    UnregisterConfig,
    UpdateConfig,
)


def extract_browser_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 中提取 [browser] 配置并转换为字典（公共配置，非节点专属）。"""
    browser_config: Dict[str, Any] = {}
    if config.has_section("browser"):
        browser_config["headless"] = config.getboolean("browser", "headless", fallback=True)
        browser_config["slow_mo"] = config.getint("browser", "slow_mo", fallback=500)
        browser_config["viewport_width"] = config.getint("browser", "viewport_width", fallback=1920)
        browser_config["viewport_height"] = config.getint("browser", "viewport_height", fallback=1080)
        browser_config["locale"] = config.get("browser", "locale", fallback="zh-CN")
        browser_config["timezone"] = config.get("browser", "timezone", fallback="Asia/Shanghai")
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        browser_config["permissions"] = (
            [p.strip() for p in permissions_str.split(",") if p.strip()] if permissions_str else ["geolocation"]
        )
        browser_config["page_timeout"] = config.getint("browser", "page_timeout", fallback=60) * 1000
    else:
        browser_config["headless"] = True
        browser_config["slow_mo"] = 500
        browser_config["viewport_width"] = 1920
        browser_config["viewport_height"] = 1080
        browser_config["locale"] = "zh-CN"
        browser_config["timezone"] = "Asia/Shanghai"
        browser_config["permissions"] = ["geolocation"]
        browser_config["page_timeout"] = 60000
    return browser_config


def load_scraper_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ScraperConfig:
    """从 ConfigParser 加载 [scraper] 配置。"""
    name = config.get("scraper", "name", fallback="数据抓取")
    log_filename = config.get("scraper", "log_filename", fallback="cde_scraper.log")
    max_refresh_retries = config.getint("scraper", "max_refresh_retries", fallback=5)
    thread_count = config.getint("scraper", "thread_count", fallback=10)
    save_dir = config.get("scraper", "save_dir", fallback="D:/projects/spider-trials/data/cde")
    file_batch_size = max(1, config.getint("scraper", "file_batch_size", fallback=100))
    max_pages = config.getint("scraper", "max_pages", fallback=-1)
    status_file = config.get(
        "scraper",
        "status_file",
        fallback="D:/projects/spider-trials/data/cde/update_status.json",
    )
    scraper_config = ScraperConfig(
        name=name,
        log_filename=log_filename,
        max_refresh_retries=max_refresh_retries,
        thread_count=thread_count,
        save_dir=save_dir,
        max_pages=max_pages,
        file_batch_size=file_batch_size,
        status_file=status_file,
    )
    if logger:
        logger.info("  任务名称: %s", scraper_config.name)
        logger.info("  日志文件名: %s", scraper_config.log_filename)
        logger.info("  最大刷新重试次数: %d", scraper_config.max_refresh_retries)
        logger.info("  并发数: %d", scraper_config.thread_count)
        logger.info("  文件批量保存条数: %d", scraper_config.file_batch_size)
        logger.info("  保存目录: %s", scraper_config.save_dir)
        logger.info("  处理最大页数: %d（-1 表示动态获取）", scraper_config.max_pages)
        logger.info("  状态文件: %s", scraper_config.status_file)
    return scraper_config


def load_update_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UpdateConfig:
    """从 ConfigParser 加载 [update] 配置。"""
    name = config.get("update", "name", fallback="滚动更新")
    log_filename = config.get("update", "log_filename", fallback="cde_update.log")
    max_count = config.getint("update", "max_count", fallback=8000)
    thread_count = max(1, config.getint("update", "thread_count", fallback=1))
    save_dir = config.get("update", "save_dir", fallback="D:/projects/spider-trials/data/cde")
    status_file = config.get(
        "update",
        "status_file",
        fallback="D:/projects/spider-trials/data/cde/update_status.json",
    )
    growth_factor = config.getfloat("update", "growth_factor", fallback=1.2)
    file_batch_size = max(1, config.getint("update", "file_batch_size", fallback=100))
    max_refresh_retries = config.getint("update", "max_refresh_retries", fallback=2)
    update_config = UpdateConfig(
        name=name,
        log_filename=log_filename,
        max_count=max_count,
        thread_count=thread_count,
        save_dir=Path(save_dir),
        status_file=Path(status_file),
        growth_factor=growth_factor,
        file_batch_size=file_batch_size,
        max_refresh_retries=max_refresh_retries,
    )
    if logger:
        logger.info("  任务名称: %s", update_config.name)
        logger.info("  日志文件名: %s", update_config.log_filename)
        logger.info("  最大记录数: %d", update_config.max_count)
        logger.info("  并发数: %d", update_config.thread_count)
        logger.info("  保存目录: %s", update_config.save_dir)
        logger.info("  状态文件: %s", update_config.status_file)
        logger.info("  增长系数: %.2f", update_config.growth_factor)
        logger.info("  文件批量保存条数: %d", update_config.file_batch_size)
        logger.info("  最大刷新重试次数: %d", update_config.max_refresh_retries)
    return update_config


def load_parser_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ParserConfig:
    """从 ConfigParser 加载 [parser] 配置。"""
    name = config.get("parser", "name", fallback="数据解析")
    parser_dir_str = config.get("parser", "parser_dir", fallback="D:\\projects\\spider-trials\\data\\cde")
    ignore_file_str = config.get("parser", "ignore_file", fallback="D:\\projects\\spider-trials\\data\\cde\\.ignore")
    thread_count = max(1, config.getint("parser", "thread_count", fallback=20))
    db_batch_size = max(1, config.getint("parser", "db_batch_size", fallback=100))
    file_batch_size = max(1, config.getint("parser", "file_batch_size", fallback=100))
    parser_dir = Path(parser_dir_str)
    ignore_file = Path(ignore_file_str)
    parser_config = ParserConfig(
        name=name,
        parser_dir=parser_dir,
        ignore_file=ignore_file,
        thread_count=thread_count,
        db_batch_size=db_batch_size,
        file_batch_size=file_batch_size,
    )
    if logger:
        logger.info("  解析目录: %s", parser_config.parser_dir)
        logger.info("  忽略文件路径: %s", parser_config.ignore_file)
        logger.info("  并发线程数: %d", parser_config.thread_count)
        logger.info("  数据库批量提交条数: %d", parser_config.db_batch_size)
        logger.info("  文件批量处理条数: %d", parser_config.file_batch_size)
    return parser_config


def load_institution_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InstitutionConfig:
    """从 ConfigParser 加载 [institution] 配置。"""
    name = config.get("institution", "name", fallback="机构提取")
    thread_count = max(1, config.getint("institution", "thread_count", fallback=1))
    institution_config = InstitutionConfig(name=name, thread_count=thread_count)
    if logger:
        logger.info("  并发线程数: %d", institution_config.thread_count)
    return institution_config


def load_investigator_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InvestigatorConfig:
    """从 ConfigParser 加载 [investigator] 配置。"""
    name = config.get("investigator", "name", fallback="研究者提取")
    thread_count = max(1, config.getint("investigator", "thread_count", fallback=1))
    investigator_config = InvestigatorConfig(name=name, thread_count=thread_count)
    if logger:
        logger.info("  并发线程数: %d", investigator_config.thread_count)
    return investigator_config


def load_sponsor_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> SponsorConfig:
    """从 ConfigParser 加载 [sponsor] 配置。"""
    name = config.get("sponsor", "name", fallback="申办方提取")
    thread_count = max(1, config.getint("sponsor", "thread_count", fallback=1))
    sponsor_config = SponsorConfig(name=name, thread_count=thread_count)
    if logger:
        logger.info("  并发线程数: %d", sponsor_config.thread_count)
    return sponsor_config


def load_check_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CheckConfig:
    """从 ConfigParser 加载 [check] 配置。"""
    name = config.get("check", "name", fallback="文件完整性检查")
    thread_count = max(1, config.getint("check", "thread_count", fallback=10))
    compare_dir = config.get("check", "compare_dir", fallback="")
    check_record_file = config.get("check", "check_record_file", fallback="check_record.json").strip()
    max_file_size = config.getint("check", "max_file_size", fallback=-1)
    check_config = CheckConfig(
        name=name,
        thread_count=thread_count,
        compare_dir=compare_dir,
        check_record_file=check_record_file,
        max_file_size=max_file_size,
    )
    if logger:
        logger.info("  比较目录: %s", check_config.compare_dir)
        logger.info("  并发线程数: %d", check_config.thread_count)
        logger.info("  检查记录文件: %s", check_config.check_record_file)
        logger.info("  最大文件大小: %d（-1 表示不限制）", check_config.max_file_size)
    return check_config


def load_compare_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CompareConfig:
    """从 ConfigParser 加载 [compare] 配置。"""
    name = config.get("compare", "name", fallback="数据对比")
    thread_count = max(1, config.getint("compare", "thread_count", fallback=1))
    compare_dir = config.get("compare", "compare_dir", fallback="")
    compared_file = config.get("compare", "compared_file", fallback="history.json")
    compare_config = CompareConfig(
        name=name,
        thread_count=thread_count,
        compare_dir=compare_dir,
        compared_file=compared_file,
    )
    if logger:
        logger.info("  比较目录: %s", compare_config.compare_dir)
        logger.info("  并发线程数: %d", compare_config.thread_count)
        logger.info("  已比较记录文件: %s", compare_config.compared_file)
    return compare_config


def load_archive_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ArchiveConfig:
    """从 ConfigParser 加载 [archive] 配置。"""
    name = config.get("archive", "name", fallback="数据归档")
    download_path = config.get("archive", "download_path", fallback="D:/projects/spider-trials/data/cde")
    compare_path = config.get(
        "archive",
        "compare_path",
        fallback="D:/projects/spider-trials/data/cde_compare",
    )
    status_file = config.get(
        "archive",
        "status_file",
        fallback="D:/projects/spider-trials/data/cde/archive_status.json",
    )
    archive_config = ArchiveConfig(
        name=name,
        download_path=Path(download_path),
        compare_path=Path(compare_path),
        status_file=Path(status_file),
    )
    if logger:
        logger.info("  下载目录: %s", archive_config.download_path)
        logger.info("  比较目录: %s", archive_config.compare_path)
        logger.info("  状态文件: %s", archive_config.status_file)
    return archive_config


def load_unregister_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UnregisterConfig:
    """从 ConfigParser 加载 [unregister] 配置。"""
    name = config.get("unregister", "name", fallback="注销记录检测")
    compare_dir = config.get("unregister", "compare_dir", fallback="")
    unregister_config = UnregisterConfig(name=name, compare_dir=compare_dir)
    if logger:
        logger.info("  比较目录: %s", unregister_config.compare_dir)
    return unregister_config


def load_merge_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> MergeConfig:
    """从 ConfigParser 加载 [merge] 配置。"""
    name = config.get("merge", "name", fallback="文件合并")
    merge_dir = config.get("merge", "merge_dir", fallback="")
    target_dir = config.get("merge", "target_dir", fallback="")
    merge_config = MergeConfig(
        name=name,
        merge_dir=Path(merge_dir) if merge_dir else None,
        target_dir=Path(target_dir) if target_dir else None,
    )
    if logger:
        logger.info("  合并目录: %s", merge_config.merge_dir)
        logger.info("  目标目录: %s", merge_config.target_dir)
    return merge_config


def load_erratum_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ErratumConfig:
    """从 ConfigParser 加载 [erratum] 配置。"""
    name = config.get("erratum", "name", fallback="勘误处理")
    log_filename = config.get("erratum", "log_filename", fallback="cde_erratum.log")
    enabled = config.getboolean("erratum", "enabled", fallback=False)
    erratum_config = ErratumConfig(name=name, log_filename=log_filename, enabled=enabled)
    if logger:
        logger.info("  任务名称: %s", erratum_config.name)
        logger.info("  日志文件名: %s", erratum_config.log_filename)
        logger.info("  是否启用: %s", erratum_config.enabled)
    return erratum_config

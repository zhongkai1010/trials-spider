"""CFDI 配置加载：仅加载 config.ini 各节点自身参数，返回对应配置类；返回前可打印配置。

复用本模块 load_cfdi_config、load_api_config；[database] 复用 common.database.load_database_config；
若需浏览器配置则复用 common.browser.load_browser_config。
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from common.database import load_database_config

from .types import (
    AddressConfig,
    APIConfig,
    ArchiveConfig,
    CFDIConfig,
    ChangeConfig,
    DownloadConfig,
    ErratumConfig,
    GeocoderConfig,
    InspectionConfig,
    InvestigatorConfig,
    ParserConfig,
    ProvinceConfig,
    ScraperConfig,
    UnregisterConfig,
    UpdateConfig,
)


def load_cfdi_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CFDIConfig:
    """从 ConfigParser 加载 [cfdi] 配置。"""
    max_download_count = config.getint("cfdi", "max_download_count", fallback=500)
    download_dir = config.get("cfdi", "download_dir", fallback="")
    save_dir = config.get("cfdi", "save_dir", fallback="")
    status_file = config.get("cfdi", "status_file", fallback="")
    if logger:
        logger.info("  最大下载数: %d", max_download_count)
        logger.info("  下载目录: %s", download_dir)
        logger.info("  保存目录: %s", save_dir)
        logger.info("  状态文件: %s", status_file)
    return CFDIConfig(
        max_download_count=max_download_count,
        download_dir=download_dir,
        save_dir=save_dir,
        status_file=status_file,
    )


def load_api_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> APIConfig:
    """从 ConfigParser 加载 [api] 配置。"""
    base_url = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
    retry_count = config.getint("api", "retry_count", fallback=3)
    timeout = config.getfloat("api", "timeout", fallback=30.0)
    user_agent = config.get(
        "api",
        "user_agent",
        fallback="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    )
    referer = config.get("api", "referer", fallback="https://beian.cfdi.org.cn/")
    request_delay = config.getfloat("api", "request_delay", fallback=1.0)
    if logger:
        logger.info("  基础URL: %s", base_url)
        logger.info("  重试次数: %d", retry_count)
        logger.info("  超时时间: %.1f 秒", timeout)
        logger.info("  请求间隔: %.1f 秒", request_delay)
        logger.info("  User-Agent: %s", user_agent)
        logger.info("  Referer: %s", referer)
    return APIConfig(
        base_url=base_url,
        retry_count=retry_count,
        timeout=timeout,
        user_agent=user_agent,
        referer=referer,
        request_delay=request_delay,
    )


def load_scraper_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ScraperConfig:
    """从 ConfigParser 加载 [scraper] + [cfdi] + [api] + [database] + [drug] + [medical_device] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    api_cfg = load_api_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("scraper", "name", fallback="数据抓取")
    log_filename = config.get("scraper", "log_filename", fallback="cfdi_scraper.log")
    enabled = config.getboolean("scraper", "enabled", fallback=True)
    drug_start_page = config.getint("drug", "start_page", fallback=1)
    drug_page_size = config.getint("drug", "page_size", fallback=4000)
    medical_start_page = config.getint("medical_device", "start_page", fallback=1)
    medical_page_size = config.getint("medical_device", "page_size", fallback=4000)

    scraper_config = ScraperConfig(
        **asdict(cfdi_cfg),
        **asdict(api_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        drug_start_page=drug_start_page,
        drug_page_size=drug_page_size,
        medical_start_page=medical_start_page,
        medical_page_size=medical_page_size,
    )

    if logger:
        logger.info("  任务名称: %s", scraper_config.name)
        logger.info("  日志文件名: %s", scraper_config.log_filename)
        logger.info("  启用状态: %s", scraper_config.enabled)
        logger.info("  药物起始页: %d，每页数量: %d", drug_start_page, drug_page_size)
        logger.info(
            "  医疗器械起始页: %d，每页数量: %d",
            medical_start_page,
            medical_page_size,
        )

    return scraper_config


def load_unregister_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UnregisterConfig:
    """从 ConfigParser 加载 [unregister] + [cfdi] + [api] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    api_cfg = load_api_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("unregister", "name", fallback="注销记录检测")
    log_filename = config.get("unregister", "log_filename", fallback="cfdi_unregister.log")
    enabled = config.getboolean("unregister", "enabled", fallback=True)
    page_size = config.getint("unregister", "page_size", fallback=5000)

    unregister_config = UnregisterConfig(
        **asdict(cfdi_cfg),
        **asdict(api_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        page_size=page_size,
    )

    if logger:
        logger.info("  任务名称: %s", unregister_config.name)
        logger.info("  日志文件名: %s", unregister_config.log_filename)
        logger.info("  每页数量: %d", page_size)
        logger.info("  启用状态: %s", unregister_config.enabled)

    return unregister_config


def load_download_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> DownloadConfig:
    """从 ConfigParser 加载 [download] + [cfdi] + [api] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    api_cfg = load_api_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("download", "name", fallback="数据下载")
    log_filename = config.get("download", "log_filename", fallback="cfdi_download.log")
    thread_count = config.getint("download", "thread_count", fallback=5)
    enabled = config.getboolean("download", "enabled", fallback=True)

    download_config = DownloadConfig(
        **asdict(cfdi_cfg),
        **asdict(api_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", download_config.name)
        logger.info("  日志文件名: %s", download_config.log_filename)
        logger.info("  线程数: %d", thread_count)
        logger.info("  启用状态: %s", enabled)

    return download_config


def load_update_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UpdateConfig:
    """从 ConfigParser 加载 [update] + [cfdi] + [api] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    api_cfg = load_api_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("update", "name", fallback="数据更新")
    log_filename = config.get("update", "log_filename", fallback="cfdi_update.log")
    thread_count = config.getint("update", "thread_count", fallback=5)
    max_page_count = config.getint("update", "max_page_count", fallback=500)
    enabled = config.getboolean("update", "enabled", fallback=True)

    update_config = UpdateConfig(
        **asdict(cfdi_cfg),
        **asdict(api_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        update_count=max_page_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  线程数: %d", thread_count)
        logger.info("  最大页数: %d", max_page_count)
        logger.info("  启用状态: %s", enabled)

    return update_config


def load_erratum_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ErratumConfig:
    """从 ConfigParser 加载 [erratum] + [cfdi] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)

    name = config.get("erratum", "name", fallback="勘误")
    log_filename = config.get("erratum", "log_filename", fallback="cfdi_erratum.log")
    enabled = config.getboolean("erratum", "enabled", fallback=True)

    erratum_config = ErratumConfig(
        **asdict(cfdi_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", erratum_config.name)
        logger.info("  日志文件名: %s", erratum_config.log_filename)
        logger.info("  启用状态: %s", enabled)

    return erratum_config


def load_change_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ChangeConfig:
    """从 ConfigParser 加载 [change] + [cfdi] + [database] 配置。使用 [cfdi] 的 download_dir 作为 HTML 读取目录。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("change", "name", fallback="机构变更比较")
    log_filename = config.get("change", "log_filename", fallback="cfdi_change.log")
    enabled = config.getboolean("change", "enabled", fallback=True)

    change_config = ChangeConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  启用状态: %s", enabled)

    return change_config


def load_parser_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ParserConfig:
    """从 ConfigParser 加载 [parser] + [cfdi] + [database] 配置。使用 [cfdi] 的 download_dir 作为 HTML 解析目录。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("parser", "name", fallback="数据解析")
    log_filename = config.get("parser", "log_filename", fallback="cfdi_parser.log")
    thread_count_str = config.get("parser", "thread_count", fallback="None")
    enabled = config.getboolean("parser", "enabled", fallback=True)

    if thread_count_str.strip().lower() == "none":
        import os

        thread_count = os.cpu_count() or 4
    else:
        thread_count = max(1, int(thread_count_str))

    parser_config = ParserConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", parser_config.name)
        logger.info("  日志文件名: %s", parser_config.log_filename)
        logger.info("  解析目录（download_dir）: %s", parser_config.download_dir)
        logger.info("  线程数: %d", thread_count)
        logger.info("  启用状态: %s", enabled)

    return parser_config


def load_address_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> AddressConfig:
    """从 ConfigParser 加载 [address] + [cfdi] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("address", "name", fallback="地址解析")
    log_filename = config.get("address", "log_filename", fallback="cfdi_address.log")
    thread_count = config.getint("address", "thread_count", fallback=4)
    enabled = config.getboolean("address", "enabled", fallback=True)

    address_config = AddressConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", address_config.name)
        logger.info("  日志文件名: %s", address_config.log_filename)
        logger.info("  线程数: %d", address_config.thread_count)
        logger.info("  启用状态: %s", address_config.enabled)

    return address_config


def load_province_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ProvinceConfig:
    """从 ConfigParser 加载 [province] + [cfdi] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("province", "name", fallback="省份补全")
    log_filename = config.get("province", "log_filename", fallback="cfdi_province.log")
    thread_count = config.getint("province", "thread_count", fallback=4)
    enabled = config.getboolean("province", "enabled", fallback=True)

    province_config = ProvinceConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", province_config.name)
        logger.info("  日志文件名: %s", province_config.log_filename)
        logger.info("  线程数: %d", province_config.thread_count)
        logger.info("  启用状态: %s", province_config.enabled)

    return province_config


def load_geocoder_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> GeocoderConfig:
    """从 ConfigParser 加载 [geocoder] + [cfdi] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("geocoder", "name", fallback="地理编码")
    log_filename = config.get("geocoder", "log_filename", fallback="cfdi_geocoder.log")
    request_delay = config.getfloat("geocoder", "request_delay", fallback=0.1)
    enabled = config.getboolean("geocoder", "enabled", fallback=True)

    geocoder_config = GeocoderConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        request_delay=request_delay,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", geocoder_config.name)
        logger.info("  日志文件名: %s", geocoder_config.log_filename)
        logger.info("  请求延迟: %.2f 秒", geocoder_config.request_delay)
        logger.info("  启用状态: %s", geocoder_config.enabled)

    return geocoder_config


def load_investigator_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InvestigatorConfig:
    """从 ConfigParser 加载 [investigator] + [cfdi] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("investigator", "name", fallback="研究者数据同步")
    log_filename = config.get("investigator", "log_filename", fallback="cfdi_investigator.log")
    thread_count = config.getint("investigator", "thread_count", fallback=3)
    enabled = config.getboolean("investigator", "enabled", fallback=True)

    investigator_config = InvestigatorConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", investigator_config.name)
        logger.info("  日志文件名: %s", investigator_config.log_filename)
        logger.info("  线程数: %d", investigator_config.thread_count)
        logger.info("  启用状态: %s", investigator_config.enabled)

    return investigator_config


def load_inspection_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InspectionConfig:
    """从 ConfigParser 加载 [inspection] + [cfdi] + [database] 配置。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("inspection", "name", fallback="监督检查数据同步")
    log_filename = config.get("inspection", "log_filename", fallback="cfdi_inspection.log")
    thread_count = config.getint("inspection", "thread_count", fallback=3)
    enabled = config.getboolean("inspection", "enabled", fallback=True)

    inspection_config = InspectionConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", inspection_config.name)
        logger.info("  日志文件名: %s", inspection_config.log_filename)
        logger.info("  线程数: %d", inspection_config.thread_count)
        logger.info("  启用状态: %s", inspection_config.enabled)

    return inspection_config


def load_archive_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ArchiveConfig:
    """从 ConfigParser 加载 [archive] + [cfdi] + [database] 配置，使用 download_dir、save_dir。"""
    cfdi_cfg = load_cfdi_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("archive", "name", fallback="数据归档")
    log_filename = config.get("archive", "log_filename", fallback="cfdi_archive.log")
    enabled = config.getboolean("archive", "enabled", fallback=True)

    archive_config = ArchiveConfig(
        **asdict(cfdi_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", archive_config.name)
        logger.info("  日志文件名: %s", archive_config.log_filename)
        logger.info("  下载目录: %s", archive_config.download_dir)
        logger.info("  保存目录: %s", archive_config.save_dir)
        logger.info("  启用状态: %s", enabled)

    return archive_config

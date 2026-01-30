"""CFDI 配置加载：仅加载 config.ini 各节点自身参数，返回对应配置类；返回前可打印配置。

公共配置 [database]/[browser]/[log] 由调用方按需读取。
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Optional

from .types import (
    AddressConfig,
    ArchiveConfig,
    ChangeConfig,
    DownloadConfig,
    ErratumConfig,
    GeocoderConfig,
    InspectionConfig,
    InvestigatorConfig,
    MergeConfig,
    ParserConfig,
    ProvinceConfig,
    ScraperConfig,
    UnregisterConfig,
    UpdateConfig,
)


def load_scraper_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ScraperConfig:
    """从 ConfigParser 加载 [scraper] + [api] + [drug] + [medical_device] 配置。"""
    name = config.get("scraper", "name", fallback="数据抓取")
    log_filename = config.get("scraper", "log_filename", fallback="cfdi_scraper.log")
    enabled = config.getboolean("scraper", "enabled", fallback=True)

    # API 配置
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

    # 药物配置
    drug_start_page = config.getint("drug", "start_page", fallback=1)
    drug_page_size = config.getint("drug", "page_size", fallback=4000)

    # 医疗器械配置
    medical_start_page = config.getint("medical_device", "start_page", fallback=1)
    medical_page_size = config.getint("medical_device", "page_size", fallback=4000)

    scraper_config = ScraperConfig(
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        base_url=base_url,
        retry_count=retry_count,
        timeout=timeout,
        user_agent=user_agent,
        referer=referer,
        request_delay=request_delay,
        drug_start_page=drug_start_page,
        drug_page_size=drug_page_size,
        medical_start_page=medical_start_page,
        medical_page_size=medical_page_size,
    )

    if logger:
        logger.info("  任务名称: %s", scraper_config.name)
        logger.info("  日志文件名: %s", scraper_config.log_filename)
        logger.info("  启用状态: %s", scraper_config.enabled)
        logger.info("  基础URL: %s", scraper_config.base_url)
        logger.info("  重试次数: %d", scraper_config.retry_count)
        logger.info("  超时时间: %.1f 秒", scraper_config.timeout)
        logger.info("  请求间隔: %.1f 秒", scraper_config.request_delay)
        logger.info("  药物起始页: %d，每页数量: %d", scraper_config.drug_start_page, scraper_config.drug_page_size)
        logger.info(
            "  医疗器械起始页: %d，每页数量: %d",
            scraper_config.medical_start_page,
            scraper_config.medical_page_size,
        )

    return scraper_config


def load_unregister_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> UnregisterConfig:
    """从 ConfigParser 加载 [unregister] + [api] 配置。"""
    name = config.get("unregister", "name", fallback="注销记录检测")
    log_filename = config.get("unregister", "log_filename", fallback="cfdi_unregister.log")
    page_size = config.getint("unregister", "page_size", fallback=5000)
    enabled = config.getboolean("unregister", "enabled", fallback=True)
    base_url = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
    timeout = config.getfloat("api", "timeout", fallback=30.0)
    retry_count = config.getint("api", "retry_count", fallback=3)
    request_delay = config.getfloat("api", "request_delay", fallback=1.0)
    user_agent = config.get(
        "api",
        "user_agent",
        fallback="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    )
    referer = config.get("api", "referer", fallback="https://beian.cfdi.org.cn/")

    unregister_config = UnregisterConfig(
        name=name,
        log_filename=log_filename,
        page_size=page_size,
        enabled=enabled,
        base_url=base_url,
        timeout=timeout,
        retry_count=retry_count,
        request_delay=request_delay,
        user_agent=user_agent,
        referer=referer,
    )

    if logger:
        logger.info("  任务名称: %s", unregister_config.name)
        logger.info("  日志文件名: %s", unregister_config.log_filename)
        logger.info("  每页数量: %d", unregister_config.page_size)
        logger.info("  启用状态: %s", unregister_config.enabled)

    return unregister_config


def load_download_config(
    config: ConfigParser,
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> DownloadConfig:
    """从 ConfigParser 加载 [download] 配置。"""
    name = config.get("download", "name", fallback="数据下载")
    log_filename = config.get("download", "log_filename", fallback="cfdi_download.log")
    thread_count = config.getint("download", "thread_count", fallback=5)
    download_path_str = config.get("download", "download_path", fallback="D:\\projects\\spider-trials\\data\\cfdi")
    max_download_count = config.getint("download", "max_download_count", fallback=500)
    enabled = config.getboolean("download", "enabled", fallback=True)
    base_url = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
    timeout = config.getfloat("download", "timeout", fallback=240.0)
    retry_count = config.getint("api", "retry_count", fallback=3)
    request_delay = config.getfloat("api", "request_delay", fallback=1.0)
    database_path = config.get("database", "database_path", fallback="")
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)

    download_path = Path(download_path_str)
    if not download_path.is_absolute() and config_path:
        download_path = (config_path.parent / download_path_str).resolve()

    download_config = DownloadConfig(
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        download_path=download_path,
        max_download_count=max_download_count,
        enabled=enabled,
        base_url=base_url,
        timeout=timeout,
        retry_count=retry_count,
        request_delay=request_delay,
        database_path=database_path,
        use_wal_mode=use_wal_mode,
        busy_timeout_ms=busy_timeout_ms,
    )

    if logger:
        logger.info("  任务名称: %s", download_config.name)
        logger.info("  日志文件名: %s", download_config.log_filename)
        logger.info("  线程数: %d", download_config.thread_count)
        logger.info("  下载路径: %s", download_config.download_path)
        logger.info("  最大下载数: %d", download_config.max_download_count)
        logger.info("  启用状态: %s", download_config.enabled)

    return download_config


def load_update_config(
    config: ConfigParser,
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> UpdateConfig:
    """从 ConfigParser 加载 [update] + [api] 配置。"""
    name = config.get("update", "name", fallback="数据更新")
    log_filename = config.get("update", "log_filename", fallback="cfdi_update.log")
    thread_count = config.getint("update", "thread_count", fallback=5)
    download_path_str = config.get("update", "download_path", fallback="D:\\projects\\spider-trials\\data\\cfdi")
    max_page_count = config.getint("update", "max_page_count", fallback=500)
    enabled = config.getboolean("update", "enabled", fallback=True)

    # API 配置
    base_url = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
    timeout = config.getfloat("update", "timeout", fallback=240.0)

    download_path = Path(download_path_str)
    if not download_path.is_absolute() and config_path:
        download_path = (config_path.parent / download_path_str).resolve()

    update_config = UpdateConfig(
        name=name,
        log_filename=log_filename,
        thread_count=thread_count,
        download_path=download_path,
        max_page_count=max_page_count,
        enabled=enabled,
        base_url=base_url,
        timeout=timeout,
    )

    if logger:
        logger.info("  任务名称: %s", update_config.name)
        logger.info("  日志文件名: %s", update_config.log_filename)
        logger.info("  线程数: %d", update_config.thread_count)
        logger.info("  下载路径: %s", update_config.download_path)
        logger.info("  最大页数: %d", update_config.max_page_count)
        logger.info("  基础URL: %s", update_config.base_url)
        logger.info("  超时时间: %.1f 秒", update_config.timeout)
        logger.info("  启用状态: %s", update_config.enabled)

    return update_config


def load_erratum_config(
    config: ConfigParser,
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> ErratumConfig:
    """从 ConfigParser 加载 [erratum] 配置。"""
    name = config.get("erratum", "name", fallback="勘误")
    log_filename = config.get("erratum", "log_filename", fallback="cfdi_erratum.log")
    process_dir_str = config.get("erratum", "process_dir", fallback="D:\\projects\\spider-trials\\data\\cfdi")
    temp_dir_str = config.get("erratum", "temp_dir", fallback="")
    enabled = config.getboolean("erratum", "enabled", fallback=True)

    process_dir = Path(process_dir_str)
    if not process_dir.is_absolute() and config_path:
        process_dir = (config_path.parent / process_dir_str).resolve()

    if not temp_dir_str:
        temp_dir = process_dir / ".erratum_tmp"
    else:
        temp_dir = Path(temp_dir_str)
        if not temp_dir.is_absolute():
            temp_dir = (process_dir / temp_dir_str).resolve()

    erratum_config = ErratumConfig(
        name=name,
        log_filename=log_filename,
        process_dir=process_dir,
        temp_dir=temp_dir,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", erratum_config.name)
        logger.info("  日志文件名: %s", erratum_config.log_filename)
        logger.info("  处理目录: %s", erratum_config.process_dir)
        logger.info("  临时目录: %s", erratum_config.temp_dir)
        logger.info("  启用状态: %s", erratum_config.enabled)

    return erratum_config


def load_parser_config(
    config: ConfigParser,
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> ParserConfig:
    """从 ConfigParser 加载 [parser] 配置。"""
    name = config.get("parser", "name", fallback="数据解析")
    log_filename = config.get("parser", "log_filename", fallback="cfdi_parser.log")
    html_dir_str = config.get("parser", "html_dir", fallback="D:\\projects\\spider-trials\\data\\cfdi")
    ignore_file_str = config.get("parser", "ignore_file", fallback="")
    thread_count_str = config.get("parser", "thread_count", fallback="None")
    enabled = config.getboolean("parser", "enabled", fallback=True)

    html_dir = Path(html_dir_str)
    if not html_dir.is_absolute() and config_path:
        html_dir = (config_path.parent / html_dir_str).resolve()

    ignore_file = None
    if ignore_file_str:
        ignore_file = Path(ignore_file_str)
        if not ignore_file.is_absolute() and config_path:
            ignore_file = (config_path.parent / ignore_file_str).resolve()

    if thread_count_str.strip().lower() == "none":
        import os

        thread_count = os.cpu_count() or 4
    else:
        thread_count = max(1, int(thread_count_str))

    parser_config = ParserConfig(
        name=name,
        log_filename=log_filename,
        html_dir=html_dir,
        ignore_file=ignore_file,
        thread_count=thread_count,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", parser_config.name)
        logger.info("  日志文件名: %s", parser_config.log_filename)
        logger.info("  HTML目录: %s", parser_config.html_dir)
        logger.info("  忽略文件: %s", parser_config.ignore_file)
        logger.info("  线程数: %d", parser_config.thread_count)
        logger.info("  启用状态: %s", parser_config.enabled)

    return parser_config


def load_address_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> AddressConfig:
    """从 ConfigParser 加载 [address] 配置。"""
    name = config.get("address", "name", fallback="地址解析")
    log_filename = config.get("address", "log_filename", fallback="cfdi_address.log")
    thread_count = config.getint("address", "thread_count", fallback=4)
    enabled = config.getboolean("address", "enabled", fallback=True)

    address_config = AddressConfig(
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
    """从 ConfigParser 加载 [province] 配置。"""
    name = config.get("province", "name", fallback="省份补全")
    log_filename = config.get("province", "log_filename", fallback="cfdi_province.log")
    thread_count = config.getint("province", "thread_count", fallback=4)
    enabled = config.getboolean("province", "enabled", fallback=True)

    province_config = ProvinceConfig(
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
    """从 ConfigParser 加载 [geocoder] 配置。"""
    name = config.get("geocoder", "name", fallback="地理编码")
    log_filename = config.get("geocoder", "log_filename", fallback="cfdi_geocoder.log")
    request_delay = config.getfloat("geocoder", "request_delay", fallback=0.1)
    enabled = config.getboolean("geocoder", "enabled", fallback=True)

    geocoder_config = GeocoderConfig(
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
    """从 ConfigParser 加载 [investigator] 配置。"""
    name = config.get("investigator", "name", fallback="研究者数据同步")
    log_filename = config.get("investigator", "log_filename", fallback="cfdi_investigator.log")
    thread_count = config.getint("investigator", "thread_count", fallback=3)
    enabled = config.getboolean("investigator", "enabled", fallback=True)

    investigator_config = InvestigatorConfig(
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
    """从 ConfigParser 加载 [inspection] 配置。"""
    name = config.get("inspection", "name", fallback="监督检查数据同步")
    log_filename = config.get("inspection", "log_filename", fallback="cfdi_inspection.log")
    thread_count = config.getint("inspection", "thread_count", fallback=3)
    enabled = config.getboolean("inspection", "enabled", fallback=True)

    inspection_config = InspectionConfig(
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
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> ArchiveConfig:
    """从 ConfigParser 加载 [archive] 配置。"""
    name = config.get("archive", "name", fallback="数据归档")
    log_filename = config.get("archive", "log_filename", fallback="cfdi_archive.log")
    download_path_str = config.get("archive", "download_path", fallback="D:\\projects\\spider-trials\\data\\cfdi")
    compare_path_str = config.get("archive", "compare_path", fallback="D:\\药物和医疗器械临床试验机构备案系统")
    enabled = config.getboolean("archive", "enabled", fallback=True)

    download_path = Path(download_path_str)
    if not download_path.is_absolute() and config_path:
        download_path = (config_path.parent / download_path_str).resolve()

    compare_path = Path(compare_path_str)
    if not compare_path.is_absolute() and config_path:
        compare_path = (config_path.parent / compare_path_str).resolve()

    archive_config = ArchiveConfig(
        name=name,
        log_filename=log_filename,
        download_path=download_path,
        compare_path=compare_path,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", archive_config.name)
        logger.info("  日志文件名: %s", archive_config.log_filename)
        logger.info("  下载路径: %s", archive_config.download_path)
        logger.info("  比较路径: %s", archive_config.compare_path)
        logger.info("  启用状态: %s", archive_config.enabled)

    return archive_config


def load_change_config(
    config: ConfigParser,
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> ChangeConfig:
    """从 ConfigParser 加载 [change] 配置。"""
    name = config.get("change", "name", fallback="机构变更比较")
    log_filename = config.get("change", "log_filename", fallback="cfdi_change.log")
    compare_dir_str = config.get("change", "compare_dir", fallback="D:\\药物和医疗器械临床试验机构备案系统")
    compared_file = config.get("change", "compared_file", fallback="history.json")
    enabled = config.getboolean("change", "enabled", fallback=True)

    compare_dir = Path(compare_dir_str)
    if not compare_dir.is_absolute() and config_path:
        compare_dir = (config_path.parent / compare_dir_str).resolve()

    change_config = ChangeConfig(
        name=name,
        log_filename=log_filename,
        compare_dir=compare_dir,
        compared_file=compared_file,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", change_config.name)
        logger.info("  日志文件名: %s", change_config.log_filename)
        logger.info("  比较目录: %s", change_config.compare_dir)
        logger.info("  已比较记录文件: %s", change_config.compared_file)
        logger.info("  启用状态: %s", change_config.enabled)

    return change_config


def load_merge_config(
    config: ConfigParser,
    config_path: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> MergeConfig:
    """从 ConfigParser 加载 [merge] 配置。"""
    name = config.get("merge", "name", fallback="文件合并")
    log_filename = config.get("merge", "log_filename", fallback="cfdi_merge.log")
    merge_dir_str = config.get("merge", "merge_dir", fallback="D:\\药物和医疗器械临床试验机构备案系统")
    target_dir_str = config.get("merge", "target_dir", fallback="D:\\药物和医疗器械临床试验机构备案系统-备份")
    enabled = config.getboolean("merge", "enabled", fallback=True)

    merge_dir = Path(merge_dir_str)
    if not merge_dir.is_absolute() and config_path:
        merge_dir = (config_path.parent / merge_dir_str).resolve()

    target_dir = Path(target_dir_str)
    if not target_dir.is_absolute() and config_path:
        target_dir = (config_path.parent / target_dir_str).resolve()

    merge_config = MergeConfig(
        name=name,
        log_filename=log_filename,
        merge_dir=merge_dir,
        target_dir=target_dir,
        enabled=enabled,
    )

    if logger:
        logger.info("  任务名称: %s", merge_config.name)
        logger.info("  日志文件名: %s", merge_config.log_filename)
        logger.info("  合并目录: %s", merge_config.merge_dir)
        logger.info("  目标目录: %s", merge_config.target_dir)
        logger.info("  启用状态: %s", merge_config.enabled)

    return merge_config

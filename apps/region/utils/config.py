"""Regions 配置加载: 从 config.ini 读取各 worker 节点参数, 返回对应配置类.

[database] 复用 common.database.load_database_config; XzqhMcaConfig、DmfwMcaConfig 继承 DatabaseConfig,
加载时合并 [database] 与本节 section 参数.
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.database import load_database_config

from .types import (
    ClassificationConfig,
    CountryCodeConfig,
    DmfwMcaConfig,
    GenerateConfig,
    XzqhMcaConfig,
)


def load_xzqh_mca_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> XzqhMcaConfig:
    """从 ConfigParser 加载 [xzqh_mca] + [database] 配置."""
    db_cfg = load_database_config(config, logger)
    name = config.get("xzqh_mca", "name", fallback="采集全国行政区划信息")
    enabled = config.getboolean("xzqh_mca", "enabled", fallback=True)
    log_filename = config.get("xzqh_mca", "log_filename", fallback="region_xzqh_mca.log")
    web_url = config.get("xzqh_mca", "web_url", fallback="")
    download_dir = config.get("xzqh_mca", "download_dir", fallback="")

    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  行政区划网址: %s", web_url)
        logger.info("  下载文件路径: %s", download_dir)

    return XzqhMcaConfig(
        **asdict(db_cfg),
        name=name,
        enabled=enabled,
        log_filename=log_filename,
        web_url=web_url,
        download_dir=download_dir,
    )


def load_dmfw_mca_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> DmfwMcaConfig:
    """从 ConfigParser 加载 [dmfw_mca] + [database] 配置."""
    db_cfg = load_database_config(config, logger)
    name = config.get("dmfw_mca", "name", fallback="采集国家地理信息数据库")
    enabled = config.getboolean("dmfw_mca", "enabled", fallback=True)
    log_filename = config.get("dmfw_mca", "log_filename", fallback="region_dmfw_mca.log")
    get_list_url = config.get(
        "dmfw_mca",
        "get_list_url",
        fallback="https://dmfw.mca.gov.cn/9095/xzqh/getList",
    )
    batch_count = config.getint("dmfw_mca", "batch_count", fallback=10)
    download_dir = config.get("dmfw_mca", "download_dir", fallback="")
    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  getList 请求地址: %s", get_list_url)
        logger.info("  批量请求数量: %d", batch_count)
        logger.info("  下载文件路径: %s", download_dir)
    return DmfwMcaConfig(
        **asdict(db_cfg),
        name=name,
        enabled=enabled,
        log_filename=log_filename,
        get_list_url=get_list_url,
        batch_count=batch_count,
        download_dir=download_dir,
    )


def load_country_code_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CountryCodeConfig:
    """从 ConfigParser 加载 [country_code] + [database] + [browser] 配置."""
    from common.browser import load_browser_config

    db_cfg = load_database_config(config, logger)
    browser_cfg = load_browser_config(config, logger)
    name = config.get("country_code", "name", fallback="国家/区划代码")
    enabled = config.getboolean("country_code", "enabled", fallback=True)
    log_filename = config.get("country_code", "log_filename", fallback="regions_country_code.log")
    web_url = config.get("country_code", "web_url", fallback="")
    download_dir = config.get("country_code", "download_dir", fallback="")
    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  国家/区划代码网址: %s", web_url)
        logger.info("  下载文件路径: %s", download_dir)
    browser_kw = asdict(browser_cfg)
    browser_kw["ignore_https_errors"] = config.getboolean("country_code", "ignore_https_errors", fallback=False)
    return CountryCodeConfig(
        **asdict(db_cfg),
        **browser_kw,
        name=name,
        enabled=enabled,
        log_filename=log_filename,
        web_url=web_url,
        download_dir=download_dir,
    )


def load_classification_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> ClassificationConfig:
    """从 ConfigParser 加载 [classification] 配置."""
    name = config.get("classification", "name", fallback="行政区域数据归类")
    enabled = config.getboolean("classification", "enabled", fallback=True)
    log_filename = config.get("classification", "log_filename", fallback="regions_classification.log")
    thread_count = config.getint("classification", "thread_count", fallback=10)
    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  线程数: %d", thread_count)
    return ClassificationConfig(
        name=name,
        enabled=enabled,
        log_filename=log_filename,
        thread_count=thread_count,
    )


def load_generate_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> GenerateConfig:
    """从 ConfigParser 加载 [generate] + [database] 配置。"""
    db_cfg = load_database_config(config, logger)
    name = config.get("generate", "name", fallback="生成地址 JSON")
    enabled = config.getboolean("generate", "enabled", fallback=True)
    log_filename = config.get("generate", "log_filename", fallback="region_generate_address.log")
    output_path = config.get(
        "generate",
        "output_path",
        fallback="D:\\projects\\spider-trials\\data\\region\\address.json",
    )
    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  address.json 输出路径: %s", output_path)
    return GenerateConfig(
        **asdict(db_cfg),
        name=name,
        enabled=enabled,
        log_filename=log_filename,
        output_path=output_path,
    )

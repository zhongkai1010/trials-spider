"""Regions 配置加载：从 config.ini 读取各 worker 节点参数，返回对应配置类."""

import logging
from configparser import ConfigParser
from typing import Optional

from .types import ClassificationConfig, QuhuaConfig, XzqhMcaConfig


def load_xzqh_mca_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> XzqhMcaConfig:
    """从 ConfigParser 加载 [xzqh_mca] 配置."""
    name = config.get("xzqh_mca", "name", fallback="采集全国行政区划信息")
    enabled = config.getboolean("xzqh_mca", "enabled", fallback=True)
    log_filename = config.get("xzqh_mca", "log_filename", fallback="regions_xzqh_mca.log")
    web_url = config.get("xzqh_mca", "web_url", fallback="")
    download_dir = config.get("xzqh_mca", "download_dir", fallback="")

    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  行政区划网址: %s", web_url)
        logger.info("  下载文件路径: %s", download_dir)

    return XzqhMcaConfig(
        name=name,
        enabled=enabled,
        log_filename=log_filename,
        web_url=web_url,
        download_dir=download_dir,
    )


def load_quhua_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> QuhuaConfig:
    """从 ConfigParser 加载 [quhua] 配置."""
    name = config.get("quhua", "name", fallback="采集区划信息")
    enabled = config.getboolean("quhua", "enabled", fallback=True)
    log_filename = config.get("quhua", "log_filename", fallback="regions_quhua.log")
    web_url = config.get("quhua", "web_url", fallback="")
    download_dir = config.get("quhua", "download_dir", fallback="")
    if logger:
        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  区划网址: %s", web_url)
        logger.info("  保存目录: %s", download_dir)
    return QuhuaConfig(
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

"""机构名称清理与映射配置加载: 仅加载 config.ini 各节点自身参数, 返回对应配置类.

[database] 复用 common.database.load_database_config; 各 worker 使用 load_xxx_config 加载
本 section + [institution] + [database] 等, 返回前可打印配置.
"""

import logging
from configparser import ConfigParser
from dataclasses import asdict
from typing import Optional

from common.browser import load_browser_config
from common.database import load_database_config

from .types import (
    CDEConfig,
    CleansingConfig,
    CnBaiduBaikeConfig,
    CNMatchConfig,
    CnSimilarityConfig,
    CTRConfig,
    InstitutionConfig,
    StandardConfig,
)


def load_institution_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> InstitutionConfig:
    """从 ConfigParser 加载 [institution] 配置."""
    cde_db_path = config.get("institution", "cde_db_path", fallback="")
    cfdi_db_path = config.get("institution", "cfdi_db_path", fallback="")
    ctr_db_path = config.get("institution", "ctr_db_path", fallback="")
    standard_file = config.get("institution", "standard_file", fallback="")
    if logger:
        logger.info("  CDE数据库路径: %s", cde_db_path)
        logger.info("  CFDI数据库路径: %s", cfdi_db_path)
        logger.info("  CTR数据库路径: %s", ctr_db_path)
        logger.info("  标准机构文件: %s", standard_file)
    return InstitutionConfig(
        cde_db_path=cde_db_path,
        cfdi_db_path=cfdi_db_path,
        ctr_db_path=ctr_db_path,
        standard_file=standard_file,
    )


def load_cde_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CDEConfig:
    """从 ConfigParser 加载 [cde] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cde", "name", fallback="CDE数据机构名称清理与映射")
    log_filename = config.get("cde", "log_filename", fallback="chictr_scraper.log")
    enabled = config.getboolean("cde", "enabled", fallback=True)
    thread_count = config.getint("cde", "thread_count", fallback=20)

    cde_config = CDEConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cde_config.name)
        logger.info("  日志文件名: %s", cde_config.log_filename)
        logger.info("  启用状态: %s", cde_config.enabled)
        logger.info("  并发线程数: %d", cde_config.thread_count)
    return cde_config


def load_ctr_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CTRConfig:
    """从 ConfigParser 加载 [ctr] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)
    thread_count = config.getint("ctr", "thread_count", fallback=20)

    name = config.get("ctr", "name", fallback="CTR数据机构名称清理与映射")
    log_filename = config.get("ctr", "log_filename", fallback="ctr.log")
    enabled = config.getboolean("ctr", "enabled", fallback=True)
    thread_count = config.getint("ctr", "thread_count", fallback=20)

    ctr_config = CTRConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", ctr_config.name)
        logger.info("  日志文件名: %s", ctr_config.log_filename)
        logger.info("  启用状态: %s", ctr_config.enabled)
        logger.info("  并发线程数: %d", ctr_config.thread_count)
    return ctr_config


def load_standard_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> StandardConfig:
    """从 ConfigParser 加载 [standard] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("standard", "name", fallback="标准机构名称基础数据")
    log_filename = config.get("standard", "log_filename", fallback="standard.log")
    enabled = config.getboolean("standard", "enabled", fallback=True)

    standard_config = StandardConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
    )
    if logger:
        logger.info("  任务名称: %s", standard_config.name)
        logger.info("  日志文件名: %s", standard_config.log_filename)
        logger.info("  启用状态: %s", standard_config.enabled)
    return standard_config


def load_cn_eng_mixed_cleansing_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [cn_eng_mixed_cleansing] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_eng_mixed_cleansing", "name", fallback="中英混合名称清洗")
    log_filename = config.get("cn_eng_mixed_cleansing", "log_filename", fallback="cn_eng_mixed_cleansing.log")
    enabled = config.getboolean("cn_eng_mixed_cleansing", "enabled", fallback=True)
    thread_count = config.getint("cn_eng_mixed_cleansing", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_eng_pure_cleansing_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [eng_pure_cleansing] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("eng_pure_cleansing", "name", fallback="纯英文机构名称清理与映射")
    log_filename = config.get("eng_pure_cleansing", "log_filename", fallback="eng_pure_cleansing.log")
    enabled = config.getboolean("eng_pure_cleansing", "enabled", fallback=True)
    thread_count = config.getint("eng_pure_cleansing", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_none_lang_cleansing_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [none_lang_cleansing] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("none_lang_cleansing", "name", fallback="无语言机构名称清理与映射")
    log_filename = config.get("none_lang_cleansing", "log_filename", fallback="none_lang_cleansing.log")
    enabled = config.getboolean("none_lang_cleansing", "enabled", fallback=True)
    thread_count = config.getint("none_lang_cleansing", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_classify_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [classify] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("classify", "name", fallback="数据分类")
    log_filename = config.get("classify", "log_filename", fallback="classify.log")
    enabled = config.getboolean("classify", "enabled", fallback=True)
    thread_count = config.getint("classify", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_cn_match_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CNMatchConfig:
    """从 ConfigParser 加载 [cn_match] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_match", "name", fallback="中文匹配")
    log_filename = config.get("cn_match", "log_filename", fallback="cn_match.log")
    enabled = config.getboolean("cn_match", "enabled", fallback=True)
    thread_count = config.getint("cn_match", "thread_count", fallback=20)
    standard_address_json_file = config.get("cn_match", "standard_address_json_file", fallback="")

    cn_match_config = CNMatchConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
        standard_address_json_file=standard_address_json_file,
    )
    if logger:
        logger.info("  任务名称: %s", cn_match_config.name)
        logger.info("  日志文件名: %s", cn_match_config.log_filename)
        logger.info("  启用状态: %s", cn_match_config.enabled)
        logger.info("  并发线程数: %d", cn_match_config.thread_count)
        logger.info("  标准地址解析文件路径: %s", cn_match_config.standard_address_json_file)
    return cn_match_config


def load_cn_similarity_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CnSimilarityConfig:
    """从 ConfigParser 加载 [cn_similarity] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_similarity", "name", fallback="中文相似度匹配")
    log_filename = config.get("cn_similarity", "log_filename", fallback="cn_similarity.log")
    enabled = config.getboolean("cn_similarity", "enabled", fallback=True)
    thread_count = config.getint("cn_similarity", "thread_count", fallback=20)
    min_similarity_to_insert = config.getfloat("cn_similarity", "min_similarity_to_insert", fallback=0.0)
    similarity_followup_above = config.getfloat(
        "cn_similarity", "similarity_followup_above", fallback=0.0
    )
    similarity_use_province_bucket = config.getboolean(
        "cn_similarity", "similarity_use_province_bucket", fallback=True
    )
    similarity_fallback_all_when_bucket_empty = config.getboolean(
        "cn_similarity", "similarity_fallback_all_when_bucket_empty", fallback=True
    )

    similarity_config = CnSimilarityConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
        min_similarity_to_insert=min_similarity_to_insert,
        similarity_followup_above=similarity_followup_above,
        similarity_use_province_bucket=similarity_use_province_bucket,
        similarity_fallback_all_when_bucket_empty=similarity_fallback_all_when_bucket_empty,
    )
    if logger:
        logger.info("  任务名称: %s", similarity_config.name)
        logger.info("  日志文件名: %s", similarity_config.log_filename)
        logger.info("  启用状态: %s", similarity_config.enabled)
        logger.info("  并发线程数: %d", similarity_config.thread_count)
        logger.info(
            "  最小写入相似度阈值 min_similarity_to_insert: %.4f (0.0~1.0; 0.0=不过滤)",
            similarity_config.min_similarity_to_insert,
        )
        logger.info(
            "  后续处理阈值 similarity_followup_above: %.4f (相似度>该值视为后续需处理; 0.0=不按此项区分)",
            similarity_config.similarity_followup_above,
        )
        logger.info(
            "  按省+市分桶 similarity_use_province_bucket: %s",
            similarity_config.similarity_use_province_bucket,
        )
        logger.info(
            "  空桶回退全量 similarity_fallback_all_when_bucket_empty: %s",
            similarity_config.similarity_fallback_all_when_bucket_empty,
        )
    return similarity_config


def load_cn_baidu_baike_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CnBaiduBaikeConfig:
    """从 ConfigParser 加载 [cn_baidu_baike] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)
    browser_cfg = load_browser_config(config, logger)

    name = config.get("cn_baidu_baike", "name", fallback="中文地址解析")
    log_filename = config.get("cn_baidu_baike", "log_filename", fallback="cn_baidu_baike.log")
    enabled = config.getboolean("cn_baidu_baike", "enabled", fallback=True)
    thread_count = config.getint("cn_baidu_baike", "thread_count", fallback=20)
    web_url = config.get("cn_baidu_baike", "web_url", fallback="")
    ignore_file = config.get("cn_baidu_baike", "ignore_file", fallback="")

    cn_baidu_baike_config = CnBaiduBaikeConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        **asdict(browser_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
        web_url=web_url,
        ignore_file=ignore_file,
    )
    if logger:
        logger.info("  任务名称: %s", cn_baidu_baike_config.name)
        logger.info("  日志文件名: %s", cn_baidu_baike_config.log_filename)
        logger.info("  启用状态: %s", cn_baidu_baike_config.enabled)
        logger.info("  并发线程数: %d", cn_baidu_baike_config.thread_count)
        logger.info("  百度百科机构名称解析网址: %s", cn_baidu_baike_config.web_url)
        logger.info("  忽略文件路径: %s", cn_baidu_baike_config.ignore_file)
    return cn_baidu_baike_config


def load_cn_classification_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [cn_classification] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_classification", "name", fallback="中文机构分类")
    log_filename = config.get("cn_classification", "log_filename", fallback="cn_classification.log")
    enabled = config.getboolean("cn_classification", "enabled", fallback=True)
    thread_count = config.getint("cn_classification", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_cn_api_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [cn_api] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_api", "name", fallback="中文机构 API")
    log_filename = config.get("cn_api", "log_filename", fallback="cn_api.log")
    enabled = config.getboolean("cn_api", "enabled", fallback=True)
    thread_count = config.getint("cn_api", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config


def load_cn_pure_cleansing_config(
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> CleansingConfig:
    """从 ConfigParser 加载 [cleansing] + [institution] + [database] 配置."""
    institution_cfg = load_institution_config(config, logger)
    db_cfg = load_database_config(config, logger)

    name = config.get("cn_pure_cleansing", "name", fallback="纯中文机构名称清理与映射")
    log_filename = config.get("cn_pure_cleansing", "log_filename", fallback="cn_pure_cleansing.log")
    enabled = config.getboolean("cn_pure_cleansing", "enabled", fallback=True)
    thread_count = config.getint("cn_pure_cleansing", "thread_count", fallback=20)

    cleansing_config = CleansingConfig(
        **asdict(institution_cfg),
        **asdict(db_cfg),
        name=name,
        log_filename=log_filename,
        enabled=enabled,
        thread_count=thread_count,
    )
    if logger:
        logger.info("  任务名称: %s", cleansing_config.name)
        logger.info("  日志文件名: %s", cleansing_config.log_filename)
        logger.info("  启用状态: %s", cleansing_config.enabled)
        logger.info("  并发线程数: %d", cleansing_config.thread_count)
    return cleansing_config

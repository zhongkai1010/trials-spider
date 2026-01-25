"""CFDI 数据抓取 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 执行抓取任务（药物和医疗器械）
4. 结果汇总和统计
"""

from configparser import ConfigParser
from logging import Logger
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME
from database.db import initialize_database_and_table
from utils.config import load_scraper_config

from .task import task_drug, task_medical_device


def _run(logger: Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据抓取主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 执行药物数据抓取
    4. 执行医疗器械数据抓取
    5. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置")
    cfg = load_scraper_config(config)
    # 构建 API 请求头（由调用方传入 common.http，不写死在公共库）
    api_headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
    }
    if cfg.get("user_agent"):
        api_headers["User-Agent"] = cfg["user_agent"]
    if cfg.get("referer"):
        api_headers["Referer"] = cfg["referer"]
    # 记录配置信息
    logger.info("  任务名称: %s", cfg.get("name", "数据抓取"))
    logger.info("  基础URL: %s", cfg.get("base_url", ""))
    logger.info("  重试次数: %d", cfg.get("retry_count", 3))
    logger.info("  请求间隔: %.1f 秒", cfg.get("request_delay", 1.0))
    logger.info("  超时时间: %.1f 秒", cfg.get("timeout", 30.0))
    logger.info("  数据库路径: %s", cfg.get("database_path", ""))
    logger.info(
        "  药物起始页: %d，每页数量: %d",
        cfg.get("drug_start_page", 1),
        cfg.get("drug_page_size", 100),
    )
    logger.info(
        "  医疗器械起始页: %d，每页数量: %d",
        cfg.get("medical_start_page", 1),
        cfg.get("medical_page_size", 100),
    )
    database_path = cfg.get("database_path")
    create_if_not_exists = cfg.get("create_if_not_exists", True)
    use_wal_mode = cfg.get("use_wal_mode", True)
    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    # 步骤结束标记
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    if init_database:
        try:
            database_path_str = initialize_database_and_table(
                logger=logger,
                database_path=Path(database_path),
                create_if_not_exists=create_if_not_exists,
                use_wal_mode=use_wal_mode,
                busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
            )
            logger.info("  数据库初始化成功，路径=%s", database_path_str)
        except RuntimeError as exc:
            logger.error("  数据库初始化失败: %s", str(exc))
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    else:
        database_path_str = str(database_path)
        logger.info("  数据库初始化，已跳过")
    # 步骤结束标记
    logger.info("-" * 60)

    # 步骤3: 执行药物数据抓取
    logger.info("步骤3: 执行药物数据抓取")
    drug_insert_count = 0
    drug_update_count = 0
    try:
        drug_insert_count, drug_update_count = task_drug(
            database_path=str(database_path),
            use_wal_mode=use_wal_mode,
            start_page=cfg.get("drug_start_page", 1),
            page_size=cfg.get("drug_page_size", 100),
            logger=logger,
            url=cfg.get("base_url", ""),
            headers=api_headers,
            timeout=cfg.get("timeout", 30.0),
            retry_count=cfg.get("retry_count", 3),
            request_delay=cfg.get("request_delay", 1.0),
            busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
        )
        logger.info("  药物数据抓取完成，插入=%d，更新=%d", drug_insert_count, drug_update_count)
    except Exception as e:
        logger.error("  药物数据抓取失败: %s", e, exc_info=True)
    # 步骤结束标记
    logger.info("-" * 60)

    # 步骤4: 执行医疗器械数据抓取
    logger.info("步骤4: 执行医疗器械数据抓取")
    medical_insert_count = 0
    medical_update_count = 0

    try:
        medical_insert_count, medical_update_count = task_medical_device(
            database_path=str(database_path),
            use_wal_mode=use_wal_mode,
            start_page=cfg.get("medical_start_page", 1),
            page_size=cfg.get("medical_page_size", 100),
            logger=logger,
            url=cfg.get("base_url", ""),
            headers=api_headers,
            timeout=cfg.get("timeout", 30.0),
            retry_count=cfg.get("retry_count", 3),
            request_delay=cfg.get("request_delay", 1.0),
            busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
        )
        logger.info(
            "  医疗器械数据抓取完成，插入=%d，更新=%d",
            medical_insert_count,
            medical_update_count,
        )
    except Exception as e:
        logger.error("  医疗器械数据抓取失败: %s", e, exc_info=True)

    # 步骤结束标记
    logger.info("-" * 60)

    # 步骤5: 结果汇总和统计
    logger.info("步骤5: 结果汇总和统计")
    total_insert = drug_insert_count + medical_insert_count
    total_update = drug_update_count + medical_update_count
    total_processed = total_insert + total_update
    logger.info("  总插入数: %d", total_insert)
    logger.info("  总更新数: %d", total_update)
    logger.info("  总处理数: %d", total_processed)

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_insert,
        "skipped": 0,
        "error": 0,
    }


def run(logger: Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据抓取 run 入口函数

    协调整个数据抓取流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行抓取任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("scraper", "name", fallback="数据抓取")

    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)
    result = _run(logger, config, init_database)
    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result

"""CFDI 注销记录检测 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化（API、数据库，参考 scraper）
2. 数据库初始化
3. 请求药物和医疗器械 API 汇总全部备案号（保证一次性获取所有数据，来检测相关数据是否删除），与 cfdi_institutions 对比并标记删除
4. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Set

from common.http import post_request
from common.log import remove_console_handlers, restore_handlers_from_config

from constants import APP_NAME
from utils.config import initialize_database_if_needed, load_database_config, load_scraper_config

from .task import task


def _fetch_registration_numbers_from_api(
    method: str,
    page_size: int,
    url: str,
    headers: Dict[str, str],
    timeout: float,
    retry_count: int,
    request_delay: float,
    logger: logging.Logger,
) -> Set[str]:
    """从 API 分页获取指定 method 下的全部 recordNo（备案号）

    Args:
        method: 接口方法，如 handle06（药物）、handle05（医疗器械）
        page_size: 每页数量
        url: 请求 URL
        headers: 请求头
        timeout: 超时时间（秒）
        retry_count: 重试次数
        request_delay: 重试前等待时间（秒）
        logger: 日志对象

    Returns:
        Set[str]: 备案号集合
    """
    result_set: Set[str] = set()
    cur_page = 1

    while True:
        result = post_request(
            url=url,
            logger=logger,
            data={"pageSize": page_size, "curPage": cur_page},
            params={"method": method, "_dt": datetime.now().strftime("%Y%m%d%H%M%S")},
            headers=headers,
            timeout=timeout,
            retry_count=retry_count,
            request_delay=request_delay,
        )

        if not isinstance(result, dict) or not result.get("success"):
            logger.warning("  %s 请求返回格式错误或 success 为 False，已获取页=%d", method, cur_page)
            break

        data_list = result.get("data", [])
        if not data_list:
            break

        for item in data_list:
            if isinstance(item, dict):
                record_no = (item.get("recordNo") or "").strip()
                if record_no:
                    result_set.add(record_no)

        if len(data_list) < page_size:
            break
        cur_page += 1

    return result_set


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 注销记录检测主流程

    执行流程：
    1. 加载配置（API、数据库通用）
    2. 数据库初始化（如果 init_database=True）
    3. 请求药物、医疗器械 API，汇总全部备案号（保证一次性获取所有数据，来检测相关数据是否删除），与 cfdi_institutions 对比，标记不在 API 中的记录为删除
    4. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    cfg = load_scraper_config(config)
    db_cfg = load_database_config(config, config_path)

    database_path = db_cfg.get("database_path")
    use_wal_mode = db_cfg.get("use_wal_mode", True)

    # 从 [unregister] 读取每页数量（保证一次性获取所有数据，来检测相关数据是否删除）
    page_size = config.getint("unregister", "page_size", fallback=5000) if config.has_section("unregister") else 5000
    drug_page_size = page_size
    medical_page_size = page_size

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 构建 API 请求头（与 scraper 一致）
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
    logger.info("  数据库路径: %s", database_path)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  API 基础 URL: %s", cfg.get("base_url", ""))
    logger.info("  药物每页: %d，医疗器械每页: %d", drug_page_size, medical_page_size)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    database_path_resolved = initialize_database_if_needed(
        logger=logger,
        config=config,
        init_database=init_database,
        config_path=config_path,
    )

    if database_path_resolved is None:
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 执行注销记录检测任务（请求 API 汇总备案号、对比、标记删除）
    logger.info("步骤3: 执行注销记录检测任务")

    # 请求药物、医疗器械接口，汇总 API 中的全部备案号
    api_registration_numbers: Set[str] = set()
    logger.info("  请求药物接口（handle06）...")
    api_registration_numbers |= _fetch_registration_numbers_from_api(
        "handle06",
        drug_page_size,
        cfg.get("base_url", ""),
        api_headers,
        cfg.get("timeout", 30.0),
        cfg.get("retry_count", 3),
        cfg.get("request_delay", 1.0),
        logger,
    )
    logger.info("  请求医疗器械接口（handle05）...")
    api_registration_numbers |= _fetch_registration_numbers_from_api(
        "handle05",
        medical_page_size,
        cfg.get("base_url", ""),
        api_headers,
        cfg.get("timeout", 30.0),
        cfg.get("retry_count", 3),
        cfg.get("request_delay", 1.0),
        logger,
    )
    logger.info("  API 合并备案号总数: %d", len(api_registration_numbers))

    remove_console_handlers(logger)

    unregister_marked = 0
    unregister_error = 0

    try:
        unregister_marked, unregister_error = task(
            database_path=str(database_path_resolved),
            use_wal_mode=use_wal_mode,
            api_registration_numbers=api_registration_numbers,
            logger=logger,
            busy_timeout_ms=db_cfg.get("busy_timeout_ms", 30000),
        )
        logger.info("  注销记录检测任务完成，标记删除=%d，失败=%d", unregister_marked, unregister_error)
    except Exception as e:
        logger.error("  注销记录检测任务失败: %s", e, exc_info=True)

    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 unregister 节点里的 log_filename
        worker_log_filename = config.get("unregister", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )
    logger.info("-" * 60)

    # 步骤4: 结果汇总和统计
    logger.info("步骤4: 结果汇总和统计")

    total_processed = unregister_marked + unregister_error

    logger.info("  注销记录检测任务: 标记删除=%d，失败=%d", unregister_marked, unregister_error)
    logger.info("  总处理数: %d", total_processed)

    return {
        "ok": True,
        "total": total_processed,
        "inserted": unregister_marked,
        "skipped": 0,
        "error": unregister_error,
    }


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 注销记录检测 run 入口函数

    协调整个注销记录检测流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行注销记录检测任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    task_name = config.get("unregister", "name", fallback="注销记录检测")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result

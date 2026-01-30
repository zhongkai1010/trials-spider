"""CFDI 注销记录检测 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化（API、数据库）
2. 数据库初始化（如需）
3. 请求药物和医疗器械 API 汇总全部备案号，与 cfdi_institutions 对比并标记删除
4. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from dataclasses import replace
from datetime import datetime
from typing import Any, Dict, Optional, Set

from common.database import database_config_from_config
from common.http import post_request
from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.worker import worker_run
from utils.config import load_unregister_config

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


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 注销记录检测主流程。数据库由 main 中 run_with_database 初始化。"""
    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置")
    unregister_config = load_unregister_config(config, logger)
    database_config = database_config_from_config(config)

    api_headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
    }
    if unregister_config.user_agent:
        api_headers["User-Agent"] = unregister_config.user_agent
    if unregister_config.referer:
        api_headers["Referer"] = unregister_config.referer

    logger.info("-" * 60)
    # endregion

    # region 步骤2: 执行注销记录检测任务（请求 API 汇总备案号、对比、标记删除）
    logger.info("步骤2: 执行注销记录检测任务")

    # 请求药物、医疗器械接口，汇总 API 中的全部备案号
    api_registration_numbers: Set[str] = set()
    logger.info("  请求药物接口（handle06）...")
    api_registration_numbers |= _fetch_registration_numbers_from_api(
        "handle06",
        unregister_config.page_size,
        unregister_config.base_url,
        api_headers,
        unregister_config.timeout,
        unregister_config.retry_count,
        unregister_config.request_delay,
        logger,
    )
    logger.info("  请求医疗器械接口（handle05）...")
    api_registration_numbers |= _fetch_registration_numbers_from_api(
        "handle05",
        unregister_config.page_size,
        unregister_config.base_url,
        api_headers,
        unregister_config.timeout,
        unregister_config.retry_count,
        unregister_config.request_delay,
        logger,
    )
    logger.info("  API 合并备案号总数: %d", len(api_registration_numbers))

    remove_console_handlers(logger)

    unregister_marked = 0
    unregister_error = 0

    try:
        unregister_marked, unregister_error = task(
            database_config=database_config,
            api_registration_numbers=api_registration_numbers,
            logger=logger,
        )
        logger.info("  注销记录检测任务完成，标记删除=%d，失败=%d", unregister_marked, unregister_error)
    except Exception as e:
        logger.error("  注销记录检测任务失败: %s", e, exc_info=True)

    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 unregister 节点里的 log_filename
        worker_log_filename = unregister_config.log_filename.strip() or None
        log_config = get_log_config_from_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 结果汇总和统计
    logger.info("步骤3: 结果汇总和统计")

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
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 注销记录检测 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

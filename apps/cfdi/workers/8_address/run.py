"""CFDI 地址解析 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 加载区域基础 JSON 数据
3. 读取待解析记录
4. 分解任务
5. 并发执行解析任务
6. 结果汇总和统计
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional

from common.address import load_region_json
from common.database import SQLiteClient
from common.log import remove_console_handlers, restore_handlers_form_section
from common.thread import split_tasks
from common.worker import worker_run
from database.cfdi_institutions import get_all_institutions_with_address
from utils.config import load_address_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 地址解析主流程。数据库可由 main 中 run_with_database 预先初始化。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        address_config = load_address_config(config, logger)
        thread_count = address_config.thread_count
        logger.info("-" * 60)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤2: 加载区域基础 JSON 数据

    logger.info("步骤2: 加载区域基础 JSON 数据")

    json_path_str = (address_config.json_path or "").strip()
    if not json_path_str:
        logger.error("  [address] json_path 未配置，无法加载区域基础数据")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    json_path = Path(json_path_str)
    if not json_path.is_absolute():
        # 相对路径时，默认相对于 apps/cfdi 目录
        json_path = Path(__file__).resolve().parent.parent.parent / json_path

    try:
        region_data = load_region_json(json_path)
    except Exception as e:  # noqa: BLE001
        logger.error("  加载区域基础 JSON 失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  区域基础 JSON 路径: %s", json_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 读取待解析记录

    logger.info("步骤3: 读取待解析记录")

    address_success = 0
    address_error = 0

    with closing(SQLiteClient(address_config.database_path, address_config)) as db:
        rows = get_all_institutions_with_address(db)
    total_count = len(rows)

    if total_count == 0:
        logger.info("  没有需要处理的地址记录")
    else:
        logger.info("  地址记录读取完成，总数 = %d", total_count)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 分解任务

    logger.info("步骤4: 分解任务")

    if total_count > 0:
        task_ranges = split_tasks(total_count, thread_count, start_index=0)
        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (s, e) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, s, e)
    else:
        logger.info("  待处理数=0，跳过分解")
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 并发执行解析任务

    logger.info("步骤5: 并发执行解析任务")

    try:
        if total_count == 0:
            logger.info("  跳过并发执行")
        else:
            remove_console_handlers(logger)
            executor = ThreadPoolExecutor(max_workers=thread_count)
            try:
                futures = {
                    executor.submit(
                        task,
                        rows[s : e + 1],
                        address_config,
                        region_data,
                        logger,
                        i,
                    ): (s, e)
                    for i, (s, e) in enumerate(task_ranges, 1)
                }
                for future in as_completed(futures):
                    su, err = future.result()
                    address_success += su
                    address_error += err
                logger.info("  地址解析任务完成，成功=%d，失败=%d", address_success, address_error)
            except KeyboardInterrupt:
                logger.warning("\n" + "-" * 60)
                logger.warning("  收到中断信号（Ctrl+C）")
                logger.warning("-" * 60)
                executor.shutdown(wait=False)
                raise
            finally:
                executor.shutdown(wait=True)
    except Exception as e:
        logger.error("  地址解析任务失败: %s", e, exc_info=True)

    finally:
        # 恢复控制台 / 文件 handler 时，使用 address 节点对应 section 的日志配置
        restore_handlers_form_section(logger, config, section)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总和统计

    logger.info("步骤6: 结果汇总和统计")

    total_processed = address_success + address_error

    logger.info("  地址解析任务: 成功=%d，失败=%d", address_success, address_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (address_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": address_success,
        "skipped": 0,
        "error": address_error,
    }

    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 地址解析 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

"""百度百科机构名称解析 run 模块。

职责：
1. 加载配置和初始化
2. 获取未匹配名称的分组数据（trials_institution_names: category=cn_pure 且 is_manual=1，按 clean_name 分组）
3. 根据分组列表和线程数划分任务范围
4. 开启多线程池按任务范围执行任务
5. 汇总结果
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Any, Dict, List, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.trials_institution_names import bulk_update_by_clean_name, fetch_grouped_clean_names
from utils.config import load_cn_baidu_baike_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """百度百科机构名称解析主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        cn_baidu_baike_config = load_cn_baidu_baike_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "opened": 0, "error": 0}

    if not cn_baidu_baike_config.enabled:
        logger.info("  当前任务未启用(enabled=False)，直接返回")
        return {"ok": True, "total": 0, "processed": 0, "opened": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("  数据库路径: %s", cn_baidu_baike_config.database_path)
    logger.info("  百度百科基础链接: %s", cn_baidu_baike_config.web_url)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取未匹配名称的分组数据

    logger.info("步骤2: 获取未匹配名称的分组数据（category=cn_pure 且 is_manual=1）")
    db = SQLiteClient(cn_baidu_baike_config.database_path, cn_baidu_baike_config)
    try:
        grouped_rows = fetch_grouped_clean_names(db, category="cn_pure", is_manual=0)
    except Exception as e:
        logger.error("  查询分组数据失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "processed": 0, "opened": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    total_groups = len(grouped_rows)
    logger.info("  clean_name 分组总数: %d", total_groups)
    logger.info("-" * 60)

    if total_groups <= 0:
        return {"ok": True, "total": 0, "processed": 0, "opened": 0, "error": 0}

    # endregion

    # region 步骤3: 根据列表数据和线程数划分任务范围

    logger.info("步骤3: 根据分组列表和线程数划分任务范围")
    thread_count = max(1, cn_baidu_baike_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(total_groups, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（分组索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (分组数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 开启多线程池按任务范围执行任务

    logger.info("步骤4: 开启多线程池按任务范围执行任务")
    worker_name = getattr(cn_baidu_baike_config, "name", "") or "百度百科机构名称解析"
    remove_console_handlers(logger)

    processed = 0
    opened = 0
    error = 0
    updates: List[Dict[str, Any]] = []
    pbar_lock = threading.Lock()

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            future_map = {
                executor.submit(
                    task,
                    start_idx,
                    end_idx,
                    i,
                    cn_baidu_baike_config,
                    logger,
                    groups=grouped_rows,
                    position=i - 1,
                    worker_name=worker_name,
                    pbar_lock=pbar_lock,
                ): (start_idx, end_idx)
                for i, (start_idx, end_idx) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats: Dict[str, Any] = future.result()
                processed += int(stats.get("processed", 0) or 0)
                opened += int(stats.get("opened", 0) or 0)
                error += int(stats.get("error", 0) or 0)
                updates_list = stats.get("updates", [])
                if isinstance(updates_list, list):
                    updates.extend(updates_list)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # 在单线程阶段统一写入数据库，避免多线程写入导致 database is locked
    if updates:
        logger.info("  开始单线程批量更新名称表记录，共 %d 个分组", len(updates))
        db_write = SQLiteClient(cn_baidu_baike_config.database_path, cn_baidu_baike_config)
        total_affected = 0
        try:
            for item in updates:
                old_clean_name = str(item.get("old_clean_name") or "").strip()
                matched_clean_name = str(item.get("matched_clean_name") or "").strip()
                if not old_clean_name or not matched_clean_name:
                    continue
                country_raw = item.get("country")
                province_raw = item.get("province")
                city_raw = item.get("city")
                district_raw = item.get("district")
                address_raw = item.get("address")
                country = str(country_raw).strip() or None if country_raw is not None else None
                province = str(province_raw).strip() or None if province_raw is not None else None
                city = str(city_raw).strip() or None if city_raw is not None else None
                district = str(district_raw).strip() or None if district_raw is not None else None
                address = str(address_raw).strip() or None if address_raw is not None else None
                affected = bulk_update_by_clean_name(
                    db_write,
                    old_clean_name=old_clean_name,
                    new_clean_name=matched_clean_name,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    is_manual=1,
                )
                total_affected += affected
        finally:
            try:
                db_write.close()
            except Exception:
                pass
        logger.info("  单线程批量更新完成，总更新行数: %d", total_affected)

    # region 步骤5: 汇总结果

    logger.info("步骤5: 汇总结果")
    logger.info("  分组总数: %d", total_groups)
    logger.info("  已处理分组数: %d", processed)
    logger.info("  打开成功数量: %d", opened)
    logger.info("  错误数: %d", error)
    if total_groups > 0:
        logger.info("  成功率: %.2f%%", ((processed - error) / total_groups * 100))
    logger.info("-" * 60)

    # endregion

    return {
        "ok": error == 0,
        "total": total_groups,
        "processed": processed,
        "opened": opened,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """百度百科机构名称解析 run 入口，供 worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

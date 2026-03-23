"""百度百科机构名称解析 run 模块。

职责：
1. 加载配置和初始化
2. 读取忽略文件（ignore_file），构建需忽略的组名集合
3. 获取未匹配名称的分组数据（trials_institution_names: category=cn_pure，按 clean_name 分组，并根据忽略集合过滤）
4. 根据分组列表和线程数划分任务范围
5. 开启多线程池按任务范围执行任务（仅采集与匹配，不写库）
6. 单线程批量写入数据库
7. 追加忽略文件（将本次通过浏览器检索过的组名写入 ignore_file）
8. 汇总结果
"""

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.trials_institution_names import bulk_update_by_clean_name, fetch_grouped_clean_names
from database.trials_standard_institutions import (
    fetch_all_standard_for_cn_match,
    get_standard_aliases_by_id,
    update_standard_aliases,
)
from utils.aliases import parse_aliases_json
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

    # region 步骤2: 读取忽略文件并构建忽略集合

    ignore_set: set[str] = set()
    ignore_path: Optional[Path] = None
    ignore_file = (cn_baidu_baike_config.ignore_file or "").strip()
    if ignore_file:
        try:
            p = Path(ignore_file)
            if not p.is_absolute():
                # 相对路径相对于 apps/institution 目录
                p = Path(__file__).resolve().parent.parent / p
            ignore_path = p
            lines: List[str] = []
            if ignore_path.exists():
                with ignore_path.open("r", encoding="utf-8") as f:
                    lines = [line.strip() for line in f.readlines()]
                ignore_set = {line for line in lines if line}
                logger.info("步骤2: 读取忽略文件，路径=%s，忽略组名数量=%d", ignore_path, len(ignore_set))
            else:
                logger.info("步骤2: 忽略文件不存在，路径=%s，跳过忽略逻辑", ignore_path)
        except Exception as e:  # noqa: BLE001
            logger.warning("步骤2: 读取忽略文件异常，将跳过忽略逻辑: %s", e)
    else:
        logger.info("步骤2: 未配置忽略文件(ignore_file 为空)，跳过忽略逻辑")

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取未匹配名称的分组数据

    logger.info("步骤3: 获取未匹配名称的分组数据（category=cn_pure）")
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

    if ignore_set:
        original_count = len(grouped_rows)
        grouped_rows = [row for row in grouped_rows if str(row.get("clean_name") or "").strip() not in ignore_set]
        logger.info(
            "  根据忽略文件过滤分组: 原始=%d, 过滤后=%d",
            original_count,
            len(grouped_rows),
        )
    total_groups = len(grouped_rows)
    logger.info("  clean_name 分组总数(过滤后): %d", total_groups)
    logger.info("-" * 60)

    if total_groups <= 0:
        return {"ok": True, "total": 0, "processed": 0, "opened": 0, "error": 0}

    # endregion

    # region 步骤4: 根据列表数据和线程数划分任务范围

    logger.info("步骤4: 根据分组列表和线程数划分任务范围")
    thread_count = max(1, cn_baidu_baike_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(total_groups, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（分组索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (分组数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 开启多线程池按任务范围执行任务

    logger.info("步骤5: 开启多线程池按任务范围执行任务")
    worker_name = getattr(cn_baidu_baike_config, "name", "") or "百度百科机构名称解析"
    remove_console_handlers(logger)

    processed = 0
    opened = 0
    error = 0
    updates: List[Dict[str, Any]] = []
    visited_names: set[str] = set()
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
                visited_list = stats.get("visited", [])
                if isinstance(visited_list, list):
                    for name in visited_list:
                        if isinstance(name, str):
                            n = name.strip()
                            if n:
                                visited_names.add(n)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 单线程更新标准机构 aliases

    if updates:
        logger.info("步骤6: 单线程更新标准机构 aliases")
        logger.info("  待处理更新项数量: %d", len(updates))
        db_write = SQLiteClient(cn_baidu_baike_config.database_path, cn_baidu_baike_config)
        updated_alias_count = 0
        try:
            for item in updates:
                standard_id_raw = item.get("standard_id")
                try:
                    standard_id = int(standard_id_raw) if standard_id_raw is not None else 0
                except Exception:
                    standard_id = 0
                if standard_id <= 0:
                    continue

                old_clean_name = str(item.get("old_clean_name") or "").strip()
                if not old_clean_name:
                    continue

                aliases_raw = get_standard_aliases_by_id(db_write, standard_id=standard_id)
                if aliases_raw is None:
                    continue

                aliases = parse_aliases_json(aliases_raw)
                alias_set = set(aliases)
                if old_clean_name in alias_set:
                    continue
                aliases.append(old_clean_name)
                alias_set.add(old_clean_name)

                update_standard_aliases(
                    db_write,
                    standard_id=standard_id,
                    aliases_json=json.dumps(aliases, ensure_ascii=False),
                )
                updated_alias_count += 1
        finally:
            try:
                db_write.close()
            except Exception:
                pass
        logger.info("  单线程 aliases 更新完成，更新条数: %d", updated_alias_count)
    else:
        logger.info("步骤6: 无待处理更新项，跳过单线程 aliases 更新")

    logger.info("-" * 60)

    # endregion

    # region 步骤7: 追加忽略文件

    if ignore_file and visited_names:
        try:
            if ignore_path is None:
                p = Path(ignore_file)
                if not p.is_absolute():
                    p = Path(__file__).resolve().parent.parent / p
                ignore_path = p
            ignore_path.parent.mkdir(parents=True, exist_ok=True)
            new_names = sorted({n for n in visited_names if n not in ignore_set})
            if new_names:
                with ignore_path.open("a", encoding="utf-8") as f:
                    for n in new_names:
                        f.write(n + "\n")
                logger.info("步骤7: 追加忽略文件成功，路径=%s，本次追加组名数量=%d", ignore_path, len(new_names))
            else:
                logger.info("步骤7: 无新的组名需要追加到忽略文件")
        except Exception as e:  # noqa: BLE001
            logger.warning("步骤7: 追加忽略文件失败: %s", e)
    else:
        logger.info("步骤7: 无需追加忽略文件（ignore_file 未配置或本次无浏览器检索组名）")

    logger.info("-" * 60)

    # endregion

    # region 步骤8: 获取最新标准机构列表

    logger.info("步骤8: 获取最新标准机构列表（含 aliases 展开）")
    latest_standard_list: List[Dict[str, object]] = []
    db_standard = SQLiteClient(cn_baidu_baike_config.database_path, cn_baidu_baike_config)
    try:
        latest_standard_list = fetch_all_standard_for_cn_match(db_standard)
        logger.info("  最新标准可匹配名称数: %d", len(latest_standard_list))
    except Exception as e:
        logger.error("  获取最新标准机构列表失败: %s", e, exc_info=True)
    finally:
        try:
            db_standard.close()
        except Exception:
            pass
    logger.info("-" * 60)

    # endregion

    # region 步骤9: 更新标准机构名称

    logger.info("步骤9: 更新标准机构名称（按最新 aliases 匹配）")
    updated_groups = 0
    affected_rows_total = 0
    if latest_standard_list:
        standard_index: Dict[str, Dict[str, object]] = {}
        for item in latest_standard_list:
            raw_clean_name = str(item.get("raw_clean_name") or "").strip()
            if not raw_clean_name or raw_clean_name in standard_index:
                continue
            standard_index[raw_clean_name] = item

        db_update = SQLiteClient(cn_baidu_baike_config.database_path, cn_baidu_baike_config)
        try:
            for row in grouped_rows:
                old_clean_name = str(row.get("clean_name") or "").strip()
                if not old_clean_name:
                    continue

                standard_row = standard_index.get(old_clean_name)
                if not standard_row:
                    continue

                new_clean_name = str(standard_row.get("clean_name") or "").strip()
                if not new_clean_name:
                    continue

                country = str(standard_row.get("country") or "").strip() or None
                province = str(standard_row.get("province") or "").strip() or None
                city = str(standard_row.get("city") or "").strip() or None
                district = str(standard_row.get("district") or "").strip() or None
                address = str(standard_row.get("address") or "").strip() or None

                affected = bulk_update_by_clean_name(
                    db_update,
                    old_clean_name=old_clean_name,
                    new_clean_name=new_clean_name,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    is_manual=1,
                )
                if affected > 0:
                    updated_groups += 1
                    affected_rows_total += affected
        finally:
            try:
                db_update.close()
            except Exception:
                pass
    logger.info("  更新分组数: %d", updated_groups)
    logger.info("  更新行数: %d", affected_rows_total)
    logger.info("-" * 60)

    # endregion

    # region 步骤10: 汇总结果

    logger.info("步骤10: 汇总结果")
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

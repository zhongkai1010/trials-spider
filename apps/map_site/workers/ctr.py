"""
CTR 机构名称写入 map_site_names 的 worker

职责：
- 从 ctr_trials_details 提取机构名称（recruitment_locations / secondary_sponsor）
- 清洗/规范化名称
- 写入 map_site_names
- 每个线程使用独立的进度条
"""

import logging
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Union

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient

from utils.database import (
    check_name_exists,
    count_ctr_trials_rows_to_process,
    fetch_ctr_trials_rows_by_range,
    insert_name_to_table,
)
from utils.utils import (
    classify_name,
    normalize_name,
    parse_address_for_site,
    split_tasks,
)


def _extract_names_from_recruitment_locations(
    row: dict,
) -> Dict[str, Dict[str, Any]]:
    """从 recruitment_locations 字段提取机构名称及地理信息"""
    names_dict: Dict[str, Dict[str, Any]] = {}

    if not row.get("recruitment_locations"):
        return names_dict

    try:
        recruitment_locations = json.loads(row["recruitment_locations"])
        if isinstance(recruitment_locations, list):
            for location in recruitment_locations:
                if isinstance(location, dict) and "institution_hospital" in location:
                    name = location.get("institution_hospital")
                    if name and str(name).strip():
                        name = str(name).strip()
                        names_dict[name] = {
                            "country": location.get("country") or None,
                            "province": location.get("province") or None,
                            "city": location.get("city") or None,
                            # recruitment_locations 中没有 district
                            "district": None,
                        }
    except (json.JSONDecodeError, TypeError, KeyError):
        pass

    return names_dict


def _extract_names_from_secondary_sponsor(
    row: dict,
) -> Dict[str, Dict[str, Any]]:
    """从 secondary_sponsor 字段提取机构名称及地理信息"""
    names_dict: Dict[str, Dict[str, Any]] = {}

    if not row.get("secondary_sponsor"):
        return names_dict

    try:
        secondary_sponsor = json.loads(row["secondary_sponsor"])
        if (
            isinstance(secondary_sponsor, dict)
            and "institution_hospital" in secondary_sponsor
        ):
            name = secondary_sponsor.get("institution_hospital")
            if name and str(name).strip():
                name = str(name).strip()
                # 根据 address 解析省市区
                address = secondary_sponsor.get("address") or ""
                province, city, district = parse_address_for_site(address)
                names_dict[name] = {
                    "country": secondary_sponsor.get("country") or None,
                    "province": province or secondary_sponsor.get("province") or None,
                    "city": city or secondary_sponsor.get("city") or None,
                    "district": district,
                }
    except (json.JSONDecodeError, TypeError, KeyError):
        pass

    return names_dict


def _extract_names_from_ctr_row(
    row: dict,
) -> Dict[str, Dict[str, Any]]:
    """从单行 ctr_trials_details 数据提取机构名称及地理信息"""
    names_dict: Dict[str, Dict[str, Any]] = {}

    # recruitment_locations 与 secondary_sponsor 分别解析后合并
    names_from_recruitment = _extract_names_from_recruitment_locations(row)
    names_from_secondary = _extract_names_from_secondary_sponsor(row)

    # recruitment_locations 结果先写入
    names_dict.update(names_from_recruitment)
    # secondary_sponsor 结果后写入，如有同名键则以 secondary_sponsor 信息为准（包含 district）
    names_dict.update(names_from_secondary)

    return names_dict


def _process_ctr_row(
    logger: logging.Logger,
    row: dict,
    db_client: SQLiteClient,
    pbar: tqdm,
) -> Dict[str, int]:
    """处理单行 ctr_trials_details 数据，返回插入统计"""
    stats = {"inserted": 0, "skipped": 0, "error": 0}
    registration_number = row.get("registration_number") or ""

    names_dict = _extract_names_from_ctr_row(row)

    for name, location_info in names_dict.items():
        # 先检查是否存在，避免不必要的计算
        try:
            if check_name_exists(
                db_client, name, registration_number, "ctr_trials_details"
            ):
                # 已存在，跳过处理
                stats["skipped"] += 1
                continue

            # 不存在，执行规范化、分类和插入
            clean_name = normalize_name(name)
            category = classify_name(name)
            ok = insert_name_to_table(
                db=db_client,
                original_name=name,
                clean_name=clean_name,
                source="ctr_trials_details",
                third_party_id=registration_number,
                category=category,
                country=location_info.get("country"),
                province=location_info.get("province"),
                city=location_info.get("city"),
                district=location_info.get("district"),
            )
            if ok:
                stats["inserted"] += 1
            else:
                stats["skipped"] += 1
        except (sqlite3.Error, ValueError) as e:
            stats["error"] += 1
            logger.error(
                "CTR 写入失败: registration_number=%s, name=%s, error=%s",
                registration_number,
                name,
                e,
                exc_info=True,
            )

    # 处理完一行后更新进度条
    pbar.update(1)
    return stats


def _process_ctr_range(
    logger: logging.Logger,
    database_path: Union[str, Path],
    use_wal_mode: bool,
    start_index: int,
    end_index: int,
    thread_id: int,
) -> Dict[str, int]:
    """线程任务：处理指定区间的记录，每个线程使用独立的进度条"""
    db_client: SQLiteClient | None = None
    stats = {"inserted": 0, "skipped": 0, "error": 0}
    total_count = end_index - start_index + 1

    try:
        db_client = SQLiteClient(
            str(database_path),
            DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_ctr_trials_rows_by_range(db_client, start_index, end_index)

        # 每个线程创建独立的进度条
        with tqdm(
            total=total_count,
            desc=f"CTR 线程{thread_id} [{start_index}-{end_index}]",
            unit="条",
            ncols=100,
            position=thread_id - 1,
            leave=False,
        ) as pbar:
            for row in rows:
                row_stats = _process_ctr_row(logger, row, db_client, pbar)
                for key in stats:
                    stats[key] += row_stats.get(key, 0)
    except (FileNotFoundError, OSError, sqlite3.Error) as e:
        logger.error(
            "CTR 子线程处理失败: start=%d end=%d, error=%s",
            start_index,
            end_index,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        if db_client is not None:
            db_client.close()
    return stats


def worker_ctr(
    logger: logging.Logger,
    database_path: Union[str, Path],
    use_wal_mode: bool,
    max_workers: int,
) -> Dict[str, Any]:
    """从 ctr_trials_details 汇总写入 map_site_names（线程池按区间处理）"""
    logger.info(
        "CTR 机构名称写入 map_site_names 任务开始执行，数据库路径=%s，WAL模式=%s，最大线程数=%d",
        database_path,
        use_wal_mode,
        max_workers,
    )
    # 主流程
    try:
        db_for_count = SQLiteClient(
            str(database_path),
            DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False),
        )
        total_rows = count_ctr_trials_rows_to_process(db_for_count)
        db_for_count.close()

        if total_rows == 0:
            logger.info("CTR 机构名称写入 map_site_names：无可处理记录")
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        task_ranges = split_tasks(total_rows, max_workers)

        inserted = 0
        skipped = 0
        error = 0

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(
                    _process_ctr_range,
                    logger,
                    database_path,
                    use_wal_mode,
                    start,
                    end,
                    thread_id,
                ): (start, end)
                for thread_id, (start, end) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                inserted += stats.get("inserted", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)

        logger.info(
            "CTR 机构名称写入 map_site_names 完成，新增=%d 条，跳过=%d 条，失败=%d 条，总计行数=%d",
            inserted,
            skipped,
            error,
            total_rows,
        )
        return {
            "ok": True,
            "total": total_rows,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }

    except (FileNotFoundError, OSError, sqlite3.Error) as e:
        logger.error("CTR worker 执行失败: %s", e, exc_info=True)
        return {"ok": False, "reason": "数据库连接或查询失败"}

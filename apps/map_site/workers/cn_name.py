"""
CN_PURE clean_name 后处理 worker（多进程 + 分段进度条）

职责：
- 从 map_site_names 表取出 category=cn_pure 的记录
- 参考旧的 utils/handle.py 规则处理 clean_name
- 将处理结果回写到 map_site_names.clean_name
- 使用多进程分段处理，每个进程使用独立的 tqdm 进度条
"""

import logging
import re
import sqlite3
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from utils.database import (
    count_map_site_names_cn_pure_rows_to_process,
    fetch_map_site_names_cn_pure_rows_by_range,
    update_map_site_names_clean_name_and_location,
)
from utils.address import parse_address
from utils.utils import split_tasks


def _process_clean_name_by_separators(
    clean_name: str,
    separators: List[str],
) -> str:
    """参考旧 handle.py 规则处理 clean_name：依次按分隔符分割，取第一个部分并保留分隔符"""
    new_clean_name = clean_name or ""

    # 如果文字中间有"号"，就按"号"进行分割，取第2个元素
    if new_clean_name and "号" in new_clean_name:
        parts = new_clean_name.split("号")
        if len(parts) >= 2:
            second_part = (parts[1] or "").strip()
            if second_part:
                new_clean_name = second_part

    # 遍历分隔符数组，依次分割取第一个，并保留分隔符
    for separator in separators:
        if not new_clean_name or separator not in new_clean_name:
            continue

        # 特殊情况：如果"医院"和"中心"同时存在，就不按"中心"分割
        if separator == "中心" and "医院" in new_clean_name:
            continue
        # 特殊情况：如果"医院"和"学院"同时存在，就不按"学院"分割
        if separator == "学院" and "医院" in new_clean_name:
            continue

        parts = new_clean_name.split(separator, 1)
        new_clean_name = parts[0] + separator

        # 特殊处理：如果分隔符是"医院"且后面紧跟着")"，则一起保留
        if separator == "医院" and len(parts) > 1:
            remaining = parts[1] or ""
            if remaining.startswith(")"):
                new_clean_name += ")"

    # 最后处理：去除名称中的所有空格
    if new_clean_name:
        new_clean_name = new_clean_name.replace(" ", "")

    return new_clean_name


def _fix_missing_medical_char_before_yuan(text: str) -> str:
    """缺字修复：文本不含“学院”但含“院”时，在“院”前补“医”

    规则：
    - 当文本包含“学院”时不处理（如“医学院”“护理学院”）
    - 当文本中完全不包含“医”，但出现“院”时，将“院”补成“医院”
    """
    if not text:
        return ""

    if "学院" in text:
        return text

    if "院" not in text:
        return text

    # 仅在文本完全不包含“医”的情况下补字，避免误改“医院/医科/中医”等已包含“医”的名称
    if "医" in text:
        return text

    return text.replace("院", "医院")


def _parse_location_from_row(
    row: Dict[str, Any],
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """根据行数据解析省市区并返回

    规则：
    - 若 address 有值：直接用 address 解析
    - 若 address 无值：使用 province/city/district 拼接成文本再解析
    """
    address = str(row.get("address") or "").strip()
    if address:
        return parse_address(address)

    province = str(row.get("province") or "").strip()
    city = str(row.get("city") or "").strip()
    district = str(row.get("district") or "").strip()

    merged = "".join([part for part in (province, city, district) if part])
    if not merged:
        return None, None, None

    return parse_address(merged)


def _process_cn_pure_row(
    logger: logging.Logger,
    db_client: SQLiteClient,
    row: Dict[str, Any],
    separators: List[str],
) -> Dict[str, int]:
    """处理单行 map_site_names(category=cn_pure) 数据，返回处理统计"""
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    try:
        record_id_raw = row.get("id")
        if record_id_raw is None:
            raise ValueError("记录缺少 id 字段")
        record_id = int(record_id_raw)
        old_clean_name = str(row.get("clean_name") or "")
        if not old_clean_name.strip():
            stats["skipped"] += 1
            stats["processed"] += 1
            return stats

        # 缺字修复：文本不含“学院”但含“院”时，在“院”前补“医”
        new_clean_name = _fix_missing_medical_char_before_yuan(old_clean_name)
        # 处理 clean_name
        new_clean_name = _process_clean_name_by_separators(new_clean_name, separators)
        # 解析省市区
        province, city, district = _parse_location_from_row(row)

        old_province = row.get("province")
        old_city = row.get("city")
        old_district = row.get("district")

        if new_clean_name != old_clean_name:
            update_map_site_names_clean_name_and_location(
                db_client,
                record_id,
                new_clean_name,
                province,
                city,
                district,
            )
            stats["updated"] += 1
        else:
            # clean_name 不变也依然回写解析到的省市区（如果有变化）
            if (province, city, district) != (old_province, old_city, old_district):
                update_map_site_names_clean_name_and_location(
                    db_client,
                    record_id,
                    old_clean_name,
                    province,
                    city,
                    district,
                )
                stats["updated"] += 1
            else:
                stats["skipped"] += 1

        stats["processed"] += 1
        return stats
    except (sqlite3.Error, ValueError, TypeError, KeyError) as e:
        stats["error"] += 1
        stats["processed"] += 1
        logger.error(
            "CN_PURE clean_name 处理失败: id=%s, clean_name=%s, error=%s",
            row.get("id"),
            row.get("clean_name"),
            e,
            exc_info=True,
        )
        return stats


def _process_cn_pure_range(
    logger: logging.Logger,
    database_path: Union[str, Path],
    use_wal_mode: bool,
    start_index: int,
    end_index: int,
    process_id: int,
    separators: List[str],
) -> Dict[str, int]:
    """子进程任务：处理指定区间记录，每个进程使用独立的进度条"""
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    total_count = end_index - start_index + 1

    try:
        db_client = SQLiteClient(
            str(database_path),
            DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_map_site_names_cn_pure_rows_by_range(
            db_client, start_index, end_index
        )

        with tqdm(
            total=total_count,
            desc=f"CN_PURE 进程{process_id} [{start_index}-{end_index}]",
            unit="条",
            ncols=100,
            position=process_id - 1,
            leave=False,
        ) as pbar:
            for row in rows:
                row_stats = _process_cn_pure_row(logger, db_client, row, separators)
                for key in stats:
                    stats[key] += row_stats.get(key, 0)
                pbar.update(1)

        return stats
    except (FileNotFoundError, OSError, sqlite3.Error) as e:
        logger.error(
            "CN_PURE 子进程处理失败: start=%d end=%d, error=%s",
            start_index,
            end_index,
            e,
            exc_info=True,
        )
        stats["error"] += 1
        return stats
    finally:
        if db_client is not None:
            db_client.close()


def worker_cn_name(
    logger: logging.Logger,
    database_path: Union[str, Path],
    use_wal_mode: bool,
    max_workers: int,
    separators: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """从 map_site_names 中处理 category=cn_pure 的 clean_name（多进程分段）"""
    if separators is None:
        separators = [" ", "医院", "中心", "学院", "醫院"]

    logger.info(
        "CN_PURE clean_name 后处理任务开始执行，数据库路径=%s，WAL模式=%s，最大进程数=%d",
        database_path,
        use_wal_mode,
        max_workers,
    )

    try:
        db_for_count = SQLiteClient(
            str(database_path),
            DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False),
        )
        total_rows = count_map_site_names_cn_pure_rows_to_process(db_for_count)
        db_for_count.close()

        if total_rows == 0:
            logger.info("CN_PURE clean_name 后处理：无可处理记录")
            return {
                "ok": True,
                "total": 0,
                "processed": 0,
                "updated": 0,
                "skipped": 0,
                "error": 0,
            }

        task_ranges = split_tasks(total_rows, max_workers)

        processed = 0
        updated = 0
        skipped = 0
        error = 0

        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(
                    _process_cn_pure_range,
                    logger,
                    database_path,
                    use_wal_mode,
                    start,
                    end,
                    process_id,
                    separators,
                ): (start, end)
                for process_id, (start, end) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                processed += stats.get("processed", 0)
                updated += stats.get("updated", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)

        logger.info(
            "CN_PURE clean_name 后处理完成，处理=%d 条，更新=%d 条，跳过=%d 条，失败=%d 条，总计=%d 条",
            processed,
            updated,
            skipped,
            error,
            total_rows,
        )
        return {
            "ok": True,
            "total": total_rows,
            "processed": processed,
            "updated": updated,
            "skipped": skipped,
            "error": error,
        }
    except (FileNotFoundError, OSError, sqlite3.Error) as e:
        logger.error("CN_PURE worker 执行失败: %s", e, exc_info=True)
        return {"ok": False, "reason": "数据库连接或查询失败"}

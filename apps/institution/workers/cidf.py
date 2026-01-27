"""
CFDI 机构名称写入 map_site_names 的 worker

职责：
- 从 cfdi_institutions 提取机构名称
- 清洗/规范化名称
- 写入 map_site_names
"""

import logging
import sqlite3
from pathlib import Path
from typing import Any, Dict, Union

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient

from utils.database import (
    check_name_exists,
    fetch_cfdi_institution_names,
    insert_name_to_table,
)
from utils.utils import (
    classify_name,
    normalize_name,
)


def _process_cidf_record(
    logger: logging.Logger,
    record: Dict[str, Any],
    db_client: SQLiteClient,
) -> Dict[str, int]:
    """处理单条 CFDI 记录，返回插入统计"""
    stats = {"inserted": 0, "skipped": 0, "error": 0}
    name = (record.get("name") or "").strip()
    if not name:
        stats["skipped"] += 1
        return stats

    source = record.get("source") or "cfdi_institutions"
    third_party_id = record.get("third_party_id") or ""

    # 先检查是否存在，避免不必要的计算
    try:
        if check_name_exists(db_client, name, third_party_id, source):
            # 已存在，跳过处理
            stats["skipped"] += 1
            return stats

        # 不存在，执行规范化、分类和插入
        clean_name = normalize_name(name)
        category = classify_name(name)
        ok = insert_name_to_table(
            db=db_client,
            original_name=name,
            clean_name=clean_name,
            source=source,
            third_party_id=third_party_id,
            category=category,
            country=record.get("country"),
            province=record.get("province"),
            city=record.get("city"),
            district=record.get("district"),
        )
        if ok:
            stats["inserted"] += 1
        else:
            stats["skipped"] += 1
    except (sqlite3.Error, ValueError) as e:
        stats["error"] += 1
        logger.error(
            "CIDF 写入失败: third_party_id=%s, name=%s, error=%s",
            third_party_id,
            name,
            e,
            exc_info=True,
        )

    return stats


def worker_cidf(
    logger: logging.Logger,
    database_path: Union[str, Path],
    use_wal_mode: bool,
    max_workers: int,
) -> Dict[str, Any]:
    """从 cfdi_institutions 写入 map_site_names"""
    logger.info(
        "CFDI 机构名称写入 map_site_names 任务开始执行，数据库路径=%s，WAL模式=%s",
        database_path,
        use_wal_mode,
    )
    try:
        db_for_fetch = SQLiteClient(
            str(database_path),
            DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False),
        )
        records = fetch_cfdi_institution_names(db_for_fetch)
        db_for_fetch.close()
        total = len(records)
        if total == 0:
            logger.info("CFDI 机构名称写入 map_site_names：无可处理记录")
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        db_client = SQLiteClient(
            str(database_path),
            DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False),
        )

        inserted = 0
        skipped = 0
        error = 0

        try:
            with tqdm(
                total=total, desc="CIDF 写入 map_site_names", unit="条", ncols=120
            ) as pbar:
                for record in records:
                    row_stats = _process_cidf_record(logger, record, db_client)
                    inserted += row_stats.get("inserted", 0)
                    skipped += row_stats.get("skipped", 0)
                    error += row_stats.get("error", 0)
                    pbar.update(1)
        finally:
            db_client.close()

        logger.info(
            "CFDI 机构名称写入 map_site_names 完成，新增=%d 条，跳过=%d 条，失败=%d 条，总计=%d 条",
            inserted,
            skipped,
            error,
            total,
        )
        return {
            "ok": True,
            "total": total,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }

    except (FileNotFoundError, OSError, sqlite3.Error) as e:
        logger.error("CIDF worker 执行失败: %s", e, exc_info=True)
        return {"ok": False, "reason": "数据库连接或查询失败"}

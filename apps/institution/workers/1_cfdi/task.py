"""CFDI数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import json
import logging
from typing import Callable, Dict

from common.database import DatabaseConfig, SQLiteClient
from database.cfdi_institutions import fetch_cfdi_institutions_range
from database.trials_benchmark_institutions import (
    insert_benchmark_institution,
    name_exists,
)
from utils.config import CIDFConfig
from utils.name import normalize_name, pick_primary_entity
from utils.name_cfdi import split_name_to_aliases


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CIDFConfig,
    logger: logging.Logger,
    *,
    progress_cb: Callable[[int], None] | None = None,
) -> Dict[str, int]:
    """处理指定区间的CFDI记录，提取机构名称并写入 trials_benchmark_institutions。

    处理流程：
    1. 判断 institution_name（即 name）是否已存在，存在则跳过
    2. 对 institution_name 调用 normalize_name 得到 clean_name
    3. 调用 split_name_to_aliases 得到 aliases
    4. 写入 name、clean_name、aliases 到数据库
    """

    stats = {"inserted": 0, "skipped": 0, "error": 0}
    total = end_idx - start_idx + 1

    read_db: SQLiteClient | None = None
    write_db: SQLiteClient | None = None
    try:
        db_cfg = DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False)
        read_db = SQLiteClient(config.cfdi_db_path, db_cfg)
        write_db = SQLiteClient(config.database_path, db_cfg)
        rows = fetch_cfdi_institutions_range(read_db, start_idx, total)

        for row in rows:
            institution_name = (row.get("institution_name") or "").strip()
            if not institution_name:
                stats["skipped"] += 1
                if progress_cb is not None:
                    progress_cb(1)
                continue

            registration_number = row.get("registration_number") or ""
            try:
                # ── 第1步：判断 name 是否已存在，存在则跳过 ──
                if name_exists(write_db, name=institution_name):
                    stats["skipped"] += 1
                    if progress_cb is not None:
                        progress_cb(1)
                    continue

                # ── 第2步：清洗名称 → clean_name ──
                clean_name = normalize_name(institution_name)
                clean_name = pick_primary_entity(clean_name)

                # ── 第3步：拆分 institution_name → aliases ──
                aliases_list = split_name_to_aliases(institution_name)
                aliases_json = json.dumps(aliases_list, ensure_ascii=False) if aliases_list else None

                # ── 第4步：写入数据库 ──
                ok = insert_benchmark_institution(
                    db=write_db,
                    name=institution_name,
                    clean_name=clean_name or None,
                    aliases=aliases_json,
                    country="中国",
                    province=row.get("province"),
                    city=row.get("city"),
                    district=row.get("district"),
                    address=row.get("address"),
                )
                if ok:
                    stats["inserted"] += 1
                else:
                    stats["skipped"] += 1
            except Exception as e:
                stats["error"] += 1
                logger.error(
                    "CFDI 写入失败: registration_number=%s, name=%s, error=%s",
                    registration_number,
                    institution_name,
                    e,
                    exc_info=True,
                )
            if progress_cb is not None:
                progress_cb(1)
    except Exception as e:
        logger.error(
            "CFDI 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        if read_db is not None:
            read_db.close()
        if write_db is not None:
            write_db.close()
    return stats

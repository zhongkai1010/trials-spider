"""CFDI数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import json
import logging
from typing import Callable, Dict

from common.database import DatabaseConfig, SQLiteClient
from database.cfdi_institutions import fetch_cfdi_institutions_range
from database.trials_standard_institutions import upsert_standard_institution
from utils.config import CIDFConfig
from utils.name import normalize_name
from utils.name_cfdi import pick_primary_entity, split_name_to_aliases


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CIDFConfig,
    logger: logging.Logger,
    *,
    progress_cb: Callable[[int], None] | None = None,
) -> Dict[str, int]:
    """处理指定区间的CFDI记录，提取机构名称并写入 trials_standard_institutions。

    处理流程：
    使用 upsert_standard_institution（INSERT ON CONFLICT(name)）：
    - 不存在则插入；已存在且 is_manual=0 则更新省市区地址；否则跳过。
    """

    stats = {"inserted": 0, "updated": 0, "skipped": 0, "error": 0}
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
                # 清洗名称与 aliases（仅在新插入时使用，冲突时 DO UPDATE 只更新省市区）
                clean_name = normalize_name(institution_name)
                clean_name = pick_primary_entity(clean_name)
                aliases_list = split_name_to_aliases(institution_name)
                aliases_json = json.dumps(aliases_list, ensure_ascii=False) if aliases_list else None

                status = upsert_standard_institution(
                    write_db,
                    name=institution_name,
                    clean_name=clean_name or None,
                    aliases=aliases_json,
                    country="中国",
                    province=row.get("province"),
                    city=row.get("city"),
                    district=row.get("district"),
                    address=row.get("address"),
                )
                if status == "inserted":
                    stats["inserted"] += 1
                elif status == "updated":
                    stats["updated"] += 1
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

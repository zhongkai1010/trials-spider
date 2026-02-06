"""CTR数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import logging
from typing import Dict

from apps.institution.utils.config import CTRConfig
from apps.institution.utils.database import (
    check_name_exists,
    fetch_ctr_trials_rows_by_range,
    insert_name_to_table,
)
from apps.institution.utils.utils import classify_name, normalize_name
from common.database import DatabaseConfig, SQLiteClient


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CTRConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定区间的CTR记录，提取机构名称并写入 map_site_names。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: CTR配置对象
        logger: 日志对象

    Returns:
        包含 inserted, skipped, error 的字典
    """
    from apps.institution.workers.ctr import _extract_names_from_ctr_row

    db_client: SQLiteClient | None = None
    stats = {"inserted": 0, "skipped": 0, "error": 0}

    try:
        db_client = SQLiteClient(
            config.ctr_db_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_ctr_trials_rows_by_range(db_client, start_idx, end_idx)

        for row in rows:
            registration_number = row.get("registration_number") or ""
            names_dict = _extract_names_from_ctr_row(row)

            for name, location_info in names_dict.items():
                try:
                    if check_name_exists(db_client, name, registration_number, "ctr_trials_details"):
                        stats["skipped"] += 1
                        continue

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
                except Exception as e:
                    stats["error"] += 1
                    logger.error(
                        "CTR 写入失败: registration_number=%s, name=%s, error=%s",
                        registration_number,
                        name,
                        e,
                        exc_info=True,
                    )
    except Exception as e:
        logger.error(
            "CTR 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        if db_client is not None:
            db_client.close()
    return stats

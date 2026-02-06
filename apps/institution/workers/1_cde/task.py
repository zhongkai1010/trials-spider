"""CDE数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import logging
from typing import Dict

from apps.institution.database.cde_trials_institutions import fetch_cde_trials_institutions_range
from apps.institution.utils.config import CDEConfig
from apps.institution.utils.database import (
    check_name_exists,
    insert_name_to_table,
)
from apps.institution.utils.name import classify_name, normalize_name
from common.database import DatabaseConfig, SQLiteClient


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CDEConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定区间的CDE记录，提取机构名称并写入 map_site_names。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: CDE配置对象
        logger: 日志对象

    Returns:
        包含 inserted, skipped, error 的字典
    """

    db_client: SQLiteClient | None = None
    stats = {"inserted": 0, "skipped": 0, "error": 0}

    try:
        db_client = SQLiteClient(
            config.cde_db_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_cde_trials_institutions_range(db_client, start_idx, end_idx)

        for row in rows:
            registration_number = row.get("registration_number") or ""
            names_dict = {}
            

            for name, location_info in names_dict.items():
                try:
                    if check_name_exists(db_client, name, registration_number, "cde_trials"):
                        stats["skipped"] += 1
                        continue

                    clean_name = normalize_name(name)
                    category = classify_name(name)
                    ok = insert_name_to_table(
                        db=db_client,
                        original_name=name,
                        clean_name=clean_name,
                        source="cde_trials",
                        third_party_id=registration_number,
                        category=category,
                        country=location_info.get("country"),
                        province=location_info.get("province"),
                        city=location_info.get("city"),
                        district=location_info.get("district"),
                        address=location_info.get("address"),
                    )
                    if ok:
                        stats["inserted"] += 1
                    else:
                        stats["skipped"] += 1
                except Exception as e:
                    stats["error"] += 1
                    logger.error(
                        "CDE 写入失败: registration_number=%s, name=%s, error=%s",
                        registration_number,
                        name,
                        e,
                        exc_info=True,
                    )
    except Exception as e:
        logger.error(
            "CDE 子线程处理失败: start=%d end=%d, error=%s",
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

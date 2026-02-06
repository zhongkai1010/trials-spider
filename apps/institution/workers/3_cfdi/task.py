"""CIDF数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 调用。
"""

import logging
from typing import Any, Dict

from apps.institution.utils.database import check_name_exists, insert_name_to_table
from apps.institution.utils.utils import classify_name, normalize_name
from common.database import SQLiteClient


def task(
    record: Dict[str, Any],
    db_client: SQLiteClient,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理单条CIDF记录，提取机构名称并写入 map_site_names。

    Args:
        record: CIDF机构记录字典，包含 third_party_id 和 name 字段
        db_client: 数据库客户端
        logger: 日志对象

    Returns:
        包含 inserted, skipped, error 的字典
    """
    stats = {"inserted": 0, "skipped": 0, "error": 0}
    name = (record.get("name") or "").strip()
    if not name:
        stats["skipped"] += 1
        return stats

    source = record.get("source") or "cfdi_institutions"
    third_party_id = record.get("third_party_id") or ""

    try:
        if check_name_exists(db_client, name, third_party_id, source):
            stats["skipped"] += 1
            return stats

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
    except Exception as e:
        stats["error"] += 1
        logger.error(
            "CIDF 写入失败: third_party_id=%s, name=%s, error=%s",
            third_party_id,
            name,
            e,
            exc_info=True,
        )
    return stats

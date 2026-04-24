"""标准研究者信息基础数据 task 模块。"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from common.database import DatabaseConfig, SQLiteClient
from database.trials_standard_institutions import find_sync_payload_for_institution_name
from database.trials_standard_investigators import fetch_cfdi_groups_range, upsert_standard_investigator


def task(
    *,
    standard_config,
    standard_institution_rows,
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """处理一个分页区间并写入标准研究者表。

    Args:
        standard_config: 标准任务配置对象，包含 cfdi_db_path / database_path 等字段。
        standard_institution_rows: 标准机构全表数据（步骤2 读取结果）。
        start: 区间起始下标（闭区间）。
        end: 区间结束下标（闭区间）。
        logger: 日志器。

    Returns:
        Dict[str, int]: 统计结果，包含 total/inserted/updated/skipped/error。
    """
    # region 步骤1: 初始化连接与统计变量

    total = 0
    inserted = 0
    updated = 0
    skipped = 0
    error = 0

    read_cfg = DatabaseConfig(
        database_path=standard_config.cfdi_db_path,
        create_if_not_exists=False,
        use_wal_mode=standard_config.use_wal_mode,
        busy_timeout_ms=standard_config.busy_timeout_ms,
        db_max_retries=standard_config.db_max_retries,
        db_retry_delay=standard_config.db_retry_delay,
    )
    read_db = SQLiteClient(standard_config.cfdi_db_path, read_cfg)
    write_db = SQLiteClient(standard_config.database_path, standard_config)

    # endregion

    try:
        # region 步骤2: 按切片读取分组数据

        limit = end - start + 1
        offset = start
        rows = fetch_cfdi_groups_range(read_db, offset=offset, limit=limit)

        # endregion

        # region 步骤3: 处理并 upsert 到标准研究者表

        for row in rows or []:
            total += 1
            institution_name = str(row.get("institution_name") or "").strip()
            principal_investigator = str(row.get("principal_investigator") or "").strip()
            if not institution_name or not principal_investigator:
                skipped += 1
                continue

            raw_specialty = str(row.get("specialty_names") or "").strip()
            specialty_values = [s.strip() for s in raw_specialty.split(",") if s and s.strip()]
            specialty_json = json.dumps(sorted(set(specialty_values)), ensure_ascii=False)
            specialty_name = specialty_json if specialty_values else None
            sync_payload = find_sync_payload_for_institution_name(
                standard_institution_rows,
                institution_name,
            )
            canonical_institution_name = (
                str(sync_payload.get("institution_clean_name") or "").strip()
                if sync_payload
                else institution_name
            )
            country = sync_payload.get("country") if sync_payload else None
            province = sync_payload.get("province") if sync_payload else None
            city = sync_payload.get("city") if sync_payload else None
            district = sync_payload.get("district") if sync_payload else None
            address = sync_payload.get("address") if sync_payload else None

            try:
                result = upsert_standard_investigator(
                    write_db,
                    name=principal_investigator,
                    clean_name=principal_investigator,
                    institution_name=canonical_institution_name,
                    institution_clean_name=canonical_institution_name,
                    specialty_name=specialty_name,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                    is_manual=0,
                )
                if result == "inserted":
                    inserted += 1
                elif result == "updated":
                    updated += 1
                else:
                    skipped += 1
            except Exception as e:  # noqa: BLE001
                error += 1
                logger.error(
                    "  写入失败: principal_investigator=%r, institution_name=%r, err=%s",
                    principal_investigator,
                    institution_name,
                    e,
                    exc_info=True,
                )
            finally:
                if pbar is not None:
                    pbar.update(1)
        # endregion
    finally:
        # region 步骤4: 关闭连接

        try:
            read_db.close()
        except Exception:
            pass
        try:
            write_db.close()
        except Exception:
            pass

        # endregion

    return {
        "total": total,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }

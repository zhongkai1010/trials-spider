"""CDE 研究者信息清理与映射 task 模块。"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from apps.investigator.utils.name import classify_name
from common.database import DatabaseConfig, SQLiteClient
from database.trials_investigator_names import fetch_cde_trials_investigators_range, upsert_trials_investigator_name


def task(
    *,
    cde_config,
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """处理一个分页区间并写入 trials_investigator_names。"""
    # region 步骤1: 初始化连接与统计变量

    total = 0
    inserted = 0
    updated = 0
    skipped = 0
    error = 0

    read_cfg = DatabaseConfig(
        database_path=cde_config.cde_db_path,
        create_if_not_exists=False,
        use_wal_mode=cde_config.use_wal_mode,
        busy_timeout_ms=cde_config.busy_timeout_ms,
        db_max_retries=cde_config.db_max_retries,
        db_retry_delay=cde_config.db_retry_delay,
    )
    read_db = SQLiteClient(cde_config.cde_db_path, read_cfg)
    write_db = SQLiteClient(cde_config.database_path, cde_config)

    # endregion

    try:
        # region 步骤2: 分页读取 cde_trials_investigators

        limit = end - start + 1
        offset = start
        rows = fetch_cde_trials_investigators_range(read_db, offset=offset, limit=limit)

        # endregion

        # region 步骤3: 字段映射并 upsert 到 trials_investigator_names

        for row in rows or []:
            total += 1
            try:
                registration_number = str(row.get("registration_number") or "").strip()
                institution_name = str(row.get("institution_name") or "").strip()
                investigator_name = str(row.get("name") or "").strip()
                if not registration_number or not institution_name or not investigator_name:
                    skipped += 1
                    continue

                result = upsert_trials_investigator_name(
                    write_db,
                    name=investigator_name,
                    clean_name=investigator_name,
                    institution_name=institution_name,
                    institution_clean_name=institution_name,
                    degree=str(row.get("degree") or "").strip() or None,
                    title=str(row.get("professional_title") or "").strip() or None,
                    phone=str(row.get("phone") or "").strip() or None,
                    email=str(row.get("email") or "").strip() or None,
                    specialty_name=None,
                    category=classify_name(investigator_name),
                    source="cde_trials",
                    third_party_id=registration_number,
                    country=str(row.get("country_or_region") or "").strip() or None,
                    province=str(row.get("province") or "").strip() or None,
                    city=str(row.get("city") or "").strip() or None,
                    district=None,
                    address=str(row.get("postal_address") or "").strip() or None,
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
                    "  CDE 写入失败: registration_number=%r, institution_name=%r, name=%r, err=%s",
                    row.get("registration_number"),
                    row.get("institution_name"),
                    row.get("name"),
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

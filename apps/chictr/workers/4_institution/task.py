"""机构解析单任务：按范围查 details(is_parsed=1)，解析 recruitment_locations 写入 institutions。"""

import json
import logging
from typing import Dict, List

from apps.chictr.database.trials_details import fetch_parsed_details_recruitment
from apps.chictr.database.trials_institutions import insert_ctr_trial_institution
from apps.chictr.utils.types import InstitutionConfig
from common.database import SQLiteClient
from common.tqdm import create_tqdm


def _parse_recruitment_locations_chinese(recruitment_locations_raw: str) -> List[Dict[str, str]]:
    """解析 recruitment_locations JSON，返回仅含中文字段的列表。"""
    if not recruitment_locations_raw or not recruitment_locations_raw.strip():
        return []
    try:
        data = json.loads(recruitment_locations_raw)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    result = []
    for item in data:
        if not isinstance(item, dict):
            continue
        result.append(
            {
                "institution_hospital": (item.get("institution_hospital") or "").strip(),
                "level": (item.get("level") or "").strip(),
                "country": (item.get("country") or "").strip(),
                "province": (item.get("province") or "").strip(),
                "city": (item.get("city") or "").strip(),
            }
        )
    return result


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    institution_config: InstitutionConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """按范围查 ctr_trials_details(is_parsed=1)，解析 recruitment_locations 写入 ctr_trials_institutions。

    同 registration_number 下 institution_name 不重复；第一条 is_lead_unit=1，其余 0。

    Args:
        start_index: 起始行索引（含），0-based。
        end_index: 结束行索引（含），闭区间。
        thread_id: 线程编号。
        institution_config: 机构解析配置（含 database_path）。
        logger: 日志。

    Returns:
        包含 total_processed、inserted、skipped、error 的字典。
    """
    total_processed = 0
    inserted = 0
    skipped = 0
    error = 0

    if start_index > end_index:
        return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

    limit = end_index - start_index + 1
    offset = start_index

    db = SQLiteClient(institution_config.database_path, institution_config)

    try:
        rows = fetch_parsed_details_recruitment(db, limit, offset)
    except Exception as e:
        logger.warning("  线程 %d 查询 ctr_trials_details 失败: %s", thread_id, e)
        try:
            db.close()
        except Exception:
            pass
        return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 1}

    total_rows = len(rows)
    pbar = create_tqdm(
        total=total_rows,
        desc=f"{institution_config.name}[{start_index}-{end_index}]",
        unit="条",
        position=thread_id - 1,
    )

    try:
        for registration_number, recruitment_locations_raw in rows:
            total_processed += 1
            registration_number = registration_number.strip()

            if not registration_number:
                error += 1
                pbar.update(1)
                continue

            locations = _parse_recruitment_locations_chinese(recruitment_locations_raw)
            for idx, loc in enumerate[Dict[str, str]](locations):
                institution_name = loc.get("institution_hospital") or ""
                if not institution_name:
                    continue
                is_lead = 1 if idx == 0 else 0
                try:
                    ok = insert_ctr_trial_institution(
                        db,
                        registration_number=registration_number,
                        institution_name=institution_name,
                        organization_level=loc.get("level") or "",
                        country=loc.get("country") or "",
                        province=loc.get("province") or "",
                        city=loc.get("city") or "",
                        district="",
                        address="",
                        is_lead_unit=is_lead,
                    )
                    if ok:
                        inserted += 1
                    else:
                        skipped += 1
                except Exception as e:
                    logger.debug(
                        "  线程 %d registration_number=%s institution_name=%s 写入异常: %s",
                        thread_id,
                        registration_number,
                        institution_name[:30],
                        e,
                    )
                    error += 1

            pbar.update(1)
            pbar.set_postfix(regno=registration_number[:20] if registration_number else "")

        return {
            "total_processed": total_processed,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }
    finally:
        pbar.close()
        try:
            db.close()
        except Exception as e:
            logger.warning("  线程 %d 关闭数据库异常: %s", thread_id, e)

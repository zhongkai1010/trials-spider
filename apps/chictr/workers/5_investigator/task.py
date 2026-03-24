"""研究者解析单任务：按范围查 details(is_parsed=1)，取研究负责人中文信息写入 ctr_trials_investigators。"""

import logging
from typing import Dict

from apps.chictr.database.trials_details import fetch_parsed_details_investigator
from apps.chictr.database.trials_investigators import insert_ctr_trial_investigator
from apps.chictr.utils.types import InvestigatorConfig
from common.address_types import RegionJson
from common.address_region import parse_address_with_region_json
from common.database import SQLiteClient
from common.tqdm import create_tqdm

# 研究负责人信息写入时 country 默认值
DEFAULT_COUNTRY = "中国"


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    investigator_config: InvestigatorConfig,
    region_data: RegionJson,
    logger: logging.Logger,
) -> Dict[str, int]:
    """按范围查 ctr_trials_details(is_parsed=1)，取研究负责人信息中文写入 ctr_trials_investigators。

    同 (registration_number, institution_name, investigator_name) 不重复；country 默认中国；
    province、city、district 由 study_leader_address 经 parse_address_with_region_json 解析写入。

    Args:
        start_index: 起始行索引（含），0-based。
        end_index: 结束行索引（含），闭区间。
        thread_id: 线程编号。
        investigator_config: 研究者解析配置（含 database_path）。
        region_data: 区域基础 JSON 数据（用于 parse_address_with_region_json）。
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

    db = SQLiteClient(investigator_config.database_path, investigator_config)

    try:
        rows = fetch_parsed_details_investigator(db, limit, offset)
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
        desc=f"{investigator_config.name}[{start_index}-{end_index}]",
        unit="条",
        position=thread_id - 1,
    )

    try:
        for row in rows:
            total_processed += 1
            (
                registration_number,
                study_leader,
                study_leader_phone,
                study_leader_fax,
                study_leader_email,
                study_leader_address,
                leader_affiliation,
            ) = (c.strip() for c in row[:7])

            if not registration_number:
                error += 1
                pbar.update(1)
                continue

            province, city, district = parse_address_with_region_json(
                study_leader_address or "", region_data
            )
            province = province or ""
            city = city or ""
            district = district or ""

            try:
                ok = insert_ctr_trial_investigator(
                    db,
                    registration_number=registration_number,
                    institution_name=leader_affiliation,
                    investigator_name=study_leader,
                    phone=study_leader_phone,
                    fax=study_leader_fax,
                    email=study_leader_email,
                    country=DEFAULT_COUNTRY,
                    province=province,
                    city=city,
                    district=district,
                    address=study_leader_address or "",
                )
                if ok:
                    inserted += 1
                else:
                    skipped += 1
            except Exception as e:
                logger.debug(
                    "  线程 %d registration_number=%s investigator_name=%s 写入异常: %s",
                    thread_id,
                    registration_number,
                    (study_leader or "")[:20],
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

"""中文地址解析任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。

当前实现（基础版）：
- 仅处理 trials_institution_names 中 category=cn_pure 且 is_manual=0 的候选记录
- 解析逻辑：
  - address 有值：用 address 调用 parse_address_with_region_json 解析省/市/区
  - address 无值：将 province+city+district 拼接成字符串，再调用 parse_address_with_region_json 解析省/市/区
- 将解析结果回写到 trials_institution_names.province/city/district（不修改 is_manual）
"""

import logging
import threading
from typing import Dict, Optional

from common.address import RegionJson, parse_address_with_region_json
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import fetch_candidates_range, update_location_fields
from utils.config import CNAddressConfig


def _concat_location_text(province: str, city: str, district: str) -> str:
    """将 province/city/district 拼接成可供解析的文本。"""
    parts = [p for p in (province.strip(), city.strip(), district.strip()) if p]
    return "".join(parts)


def _needs_update(old_val: str, new_val: Optional[str]) -> bool:
    """判断 new_val 是否需要回写（new_val 非空且与 old_val 不同）。"""
    if not new_val:
        return False
    return (old_val or "").strip() != new_val.strip()


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CNAddressConfig,
    region_data: RegionJson,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "中文地址解析",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的候选记录，解析地址并回写省市区字段。"""
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    total = end_idx - start_idx + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="条",
        position=position,
        leave=True,
    )

    try:
        db_client = SQLiteClient(
            config.database_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_candidates_range(db_client, start_idx, total, category="cn_pure", is_manual=0)

        for row in rows:
            try:
                record_id: int = row["id"]
                address = str(row.get("address") or "").strip()
                old_country = str(row.get("country") or "").strip()
                old_province = str(row.get("province") or "").strip()
                old_city = str(row.get("city") or "").strip()
                old_district = str(row.get("district") or "").strip()

                text_for_parse = address
                if not text_for_parse:
                    text_for_parse = _concat_location_text(old_province, old_city, old_district)

                if not text_for_parse:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                province, city, district = parse_address_with_region_json(text_for_parse, region_data)

                # 若 address 有值但解析失败，且 province/city/district 拼接后有内容，则再尝试一次
                if address and not (province or city or district):
                    fallback_text = _concat_location_text(old_province, old_city, old_district)
                    if fallback_text:
                        province, city, district = parse_address_with_region_json(
                            fallback_text, region_data
                        )

                if not (province or city or district):
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                if (
                    _needs_update(old_province, province)
                    or _needs_update(old_city, city)
                    or _needs_update(old_district, district)
                ):
                    stats["updated"] += update_location_fields(
                        db_client,
                        record_id=record_id,
                        country="中国" if (old_country != "中国") else None,
                        province=province,
                        city=city,
                        district=district,
                    )
                else:
                    stats["skipped"] += 1

                stats["processed"] += 1
            except Exception as e:
                stats["error"] += 1
                stats["processed"] += 1
                logger.error(
                    "CN_ADDRESS 处理失败: id=%s, name=%s, error=%s",
                    row.get("id"),
                    row.get("name"),
                    e,
                    exc_info=True,
                )
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_ADDRESS 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        with _lock:
            pbar.close()
        if db_client is not None:
            db_client.close()
    return stats


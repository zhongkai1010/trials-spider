"""中文匹配任务处理模块（cn_match）。

提供任务处理函数，供 run.py 按任务范围调用。

处理逻辑（简化版）：
- 仅处理 trials_institution_names 中 category=cn_pure 且 is_manual=0 的记录（候选集）
- run.py 在启动前已预加载 trials_standard_institutions 全量数据并展开 aliases，构建匹配列表
- 本模块仅使用预加载的匹配列表（基于 clean_name 直接查字典）进行匹配，不再访问 standard 表
- 匹配成功则将 standard 的 country/province/city/district/address 回写到 trials_institution_names，并置 is_manual=1
"""

import logging
import threading
from typing import Dict, Optional, Sequence

from common.address import (
    RegionJson,
    parse_address_with_region_json,
    parse_city_with_region_json,
    parse_district_with_region_json,
    parse_province_with_region_json,
)
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import (
    fetch_candidates_range,
    update_location_fields,
    update_name_location_and_manual,
)
from utils.config import CNMatchConfig


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CNMatchConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "中文匹配",
    pbar_lock: Optional[threading.Lock] = None,
    standard_list: Sequence[Dict[str, object]] | None = None,
    standard_region_json: RegionJson | None = None,
) -> Dict[str, int]:
    """处理指定区间的 cn_match 候选记录并回写匹配到的位置信息。

    每条记录的处理步骤：
    1. 读取 clean_name（候选集保证 is_manual=0）；为空则跳过
    2. 用 clean_name 在 standard 表中匹配（clean_name/name/aliases）
    3. 匹配成功则回写 country/province/city/district/address，并置 is_manual=1

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        pbar_lock: 进度条线程锁

    Returns:
        包含 processed, updated, skipped, error 的字典
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()

    # 构建 raw_clean_name -> 标准行 的索引；匹配时回写 province/city/district/address/clean_name
    standard_index: Dict[str, Dict[str, object]] = {}
    if standard_list:
        for item in standard_list:
            raw = str(item.get("raw_clean_name") or "").strip()
            if not raw or raw in standard_index:
                continue
            standard_index[raw] = dict(item)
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

                clean_name = str(row.get("clean_name") or "").strip()

                # ── 第1步：clean_name 为空则跳过 ──
                if not clean_name:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # ── 第2步：trials_institution_names.clean_name 与 standard 的 raw_clean_name 匹配 ──
                standard_row = standard_index.get(clean_name)

                # ── 第3步：匹配成功则回写 standard 的 clean_name、province、city、district、address ──
                matched = False
                if standard_row:
                    standard_clean_name = str(standard_row.get("clean_name") or "").strip() or None
                    country = str(standard_row.get("country") or "").strip() or None
                    province = str(standard_row.get("province") or "").strip() or None
                    city = str(standard_row.get("city") or "").strip() or None
                    district = str(standard_row.get("district") or "").strip() or None
                    address = str(standard_row.get("address") or "").strip() or None

                    if standard_clean_name or country or province or city or district or address:
                        update_name_location_and_manual(
                            db_client,
                            record_id,
                            clean_name=standard_clean_name,
                            country=country,
                            province=province,
                            city=city,
                            district=district,
                            address=address,
                            is_manual=1,
                        )
                        stats["updated"] += 1
                        matched = True

                # ── 第4步：匹配失败则尝试根据 address 解析 province/city/district（is_manual=0） ──
                if not matched:
                    if standard_region_json is not None:
                        record_address = str(row.get("address") or "").strip()
                        if not record_address:
                            province_raw = str(row.get("province") or "").strip()
                            city_raw = str(row.get("city") or "").strip()
                            district_raw = str(row.get("district") or "").strip()

                            # region 当 address 为空：按省 -> 市 -> 区层级解析
                            parsed_province = parse_province_with_region_json(
                                province_raw,
                                standard_region_json,
                            )
                            if not parsed_province:
                                stats["skipped"] += 1
                            else:
                                parsed_city = parse_city_with_region_json(
                                    province_raw,
                                    city_raw,
                                    standard_region_json,
                                )
                                if not parsed_city:
                                    stats["skipped"] += 1
                                else:
                                    parsed_district = parse_district_with_region_json(
                                        province_raw,
                                        city_raw,
                                        district_raw,
                                        standard_region_json,
                                    )
                                    if not parsed_district:
                                        stats["skipped"] += 1
                                    else:
                                        update_location_fields(
                                            db_client,
                                            record_id=record_id,
                                            province=parsed_province,
                                            city=parsed_city,
                                            district=parsed_district,
                                            only_when_not_manual=True,
                                        )
                                        stats["updated"] += 1
                            # endregion
                            continue

                        parsed_province, parsed_city, parsed_district = parse_address_with_region_json(
                            record_address,
                            standard_region_json,
                        )
                        if parsed_province or parsed_city or parsed_district:
                            update_location_fields(
                                db_client,
                                record_id=record_id,
                                province=parsed_province,
                                city=parsed_city,
                                district=parsed_district,
                                only_when_not_manual=True,
                            )
                            stats["updated"] += 1
                        else:
                            stats["skipped"] += 1
                    else:
                        stats["skipped"] += 1

                stats["processed"] += 1
            except Exception as e:
                stats["error"] += 1
                stats["processed"] += 1
                logger.error(
                    "CN_MATCH 处理失败: id=%s, name=%s, error=%s",
                    row.get("id"),
                    row.get("name"),
                    e,
                    exc_info=True,
                )
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_MATCH 子线程处理失败: start=%d end=%d, error=%s",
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

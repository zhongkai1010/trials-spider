"""1_standard 任务拆分模块。

中间数据格式（步骤2~4）统一为扩展条目列表，字段与
`data/institution/trials_standard_institutions.json` 一致：
{
  name, clean_name, raw_clean_name,
  country, province, city, district, address
}

步骤5 写库时才把扩展条目转换为数据库所需字段（例如 `aliases` JSON 字符串）。
"""

from __future__ import annotations

import json
import logging
from typing import Dict, List, Tuple

from common.database import DatabaseConfig, SQLiteClient
from database.cfdi_institutions import fetch_cfdi_institutions_all
from database.trials_standard_institutions import upsert_standard_institution
from utils.aliases import normalize_aliases
from utils.name_cfdi import clean_name as clean_cfdi_name
from utils.name_cfdi_aliases import split_name_to_aliases
from utils.utils import _entry_key, _norm_str_or_none


def task_read_cfdi(
    *,
    standard_config,
    logger: logging.Logger,
) -> Tuple[List[dict], int]:
    """从 cfdi_institutions 读取数据并输出 `standard_rows` 扩展条目列表（不写库）。

    Returns:
        (standard_rows, error_count)
    """

    logger.info("步骤2: 读取 cfdi_institutions 并生成扩展条目格式")

    by_key: Dict[tuple[str, str], dict] = {}

    skipped_cfdi_empty_name = 0
    error_cfdi = 0

    read_db_cfg = DatabaseConfig(
        use_wal_mode=standard_config.use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=standard_config.busy_timeout_ms,
        db_max_retries=standard_config.db_max_retries,
        db_retry_delay=standard_config.db_retry_delay,
    )

    read_db: SQLiteClient | None = None
    try:
        read_db = SQLiteClient(standard_config.cfdi_db_path, read_db_cfg)
        rows = fetch_cfdi_institutions_all(read_db)
        logger.info("  cfdi_institutions 总记录数: %d", len(rows or []))

        for row in rows or []:
            try:
                institution_name = (row.get("institution_name") or "").strip()
                if not institution_name:
                    skipped_cfdi_empty_name += 1
                    continue

                clean_name_val = clean_cfdi_name(institution_name)
                aliases_list = split_name_to_aliases(institution_name)

                province = _norm_str_or_none(row.get("province"))
                city = _norm_str_or_none(row.get("city"))
                district = _norm_str_or_none(row.get("district"))
                address = _norm_str_or_none(row.get("address"))
                country = "中国"

                for raw_clean_name in aliases_list:
                    raw = str(raw_clean_name or "").strip()
                    if not raw:
                        continue
                    key = _entry_key(institution_name, raw)
                    by_key[key] = {
                        "name": institution_name,
                        "clean_name": clean_name_val,
                        "raw_clean_name": raw,
                        "country": country,
                        "province": province,
                        "city": city,
                        "district": district,
                        "address": address,
                    }
            except Exception:
                error_cfdi += 1
                logger.error(
                    "  CFDI 合并失败: institution_name=%r",
                    row.get("institution_name"),
                    exc_info=True,
                )
    except Exception as e:
        error_cfdi += 1
        logger.error("  查询 cfdi_institutions 全量失败: %s", e, exc_info=True)
    finally:
        try:
            if read_db is not None:
                read_db.close()
        except Exception:
            pass

    logger.info(
        "  CFDI 合并统计（空 name/错误）: %d / %d",
        skipped_cfdi_empty_name,
        error_cfdi,
    )
    logger.info("-" * 60)
    return list(by_key.values()), error_cfdi


def task_merge_standard_rows_by_xlsx_priority(
    *,
    cfdi_rows: List[dict],
    xlsx_rows: List[dict],
    logger: logging.Logger,
) -> Tuple[List[dict], int]:
    """合并 CFDI 与 xlsx 的 standard_rows。

    合并规则：
    - 主维度按 `name` 分组。
    - 同一 `name` 下，再按 `raw_clean_name` 去重。
    - 若同 `name` 且同 `raw_clean_name` 同时存在于 CFDI 与 xlsx，
      该条记录的其他字段以 xlsx 行为准。
    - 仅在上述“同 name + 同 raw_clean_name”场景发生覆盖，
      其它记录保留。

    Args:
        cfdi_rows: 从 cfdi_institutions 解析得到的扩展条目列表。
        xlsx_rows: 从标准 xlsx 解析得到的扩展条目列表（优先级更高）。
        logger: 日志记录器。

    Returns:
        (merged_rows, error_code)；错误码为 0/1。
    """
    try:
        # name -> (raw_clean_name -> row)
        by_name_raw: Dict[str, Dict[str, dict]] = {}

        for it in cfdi_rows:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            raw = str(it.get("raw_clean_name") or "").strip()
            if not name or not raw:
                continue
            if name not in by_name_raw:
                by_name_raw[name] = {}
            # CFDI 先落盘，后续只有“同 name + 同 raw”时才会被 xlsx 覆盖。
            by_name_raw[name][raw] = dict(it)

        for it in xlsx_rows:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            raw = str(it.get("raw_clean_name") or "").strip()
            if not name or not raw:
                continue
            if name not in by_name_raw:
                by_name_raw[name] = {}
            # 同 name + 同 raw_clean_name 时，以 xlsx 的其它字段为准。
            by_name_raw[name][raw] = dict(it)

        merged_by_key: Dict[tuple[str, str], dict] = {}
        for name, raw_map in by_name_raw.items():
            for raw, row in raw_map.items():
                merged_by_key[_entry_key(name, raw)] = row

        merged = list(merged_by_key.values())
        return merged, 0
    except Exception as e:
        logger.error("步骤4: 合并 standard_rows 失败: %s", e, exc_info=True)
        return [], 1


def task_write_db(
    *,
    standard_config,
    standard_rows: List[dict],
    logger: logging.Logger,
) -> Tuple[int, int, int, int, int]:
    """步骤5：按 standard_rows 聚合后写入 trials_standard_institutions。"""

    logger.info("步骤5: 写入 trials_standard_institutions（仅基于 standard_rows 聚合）")

    dbw = SQLiteClient(standard_config.database_path, standard_config)
    inserted = 0
    updated = 0
    skipped = 0
    error = 0

    # clean_name 唯一聚合：clean_name 重复时合并 aliases（去重），并汇总其它字段。
    grouped_by_clean: Dict[str, dict] = {}
    try:
        for it in standard_rows:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            clean_name_val = str(it.get("clean_name") or "").strip()
            if not name or not clean_name_val:
                continue

            if clean_name_val not in grouped_by_clean:
                grouped_by_clean[clean_name_val] = {
                    "name": name,
                    "clean_name": clean_name_val,
                    "aliases": [],
                    "alias_seen": set(),
                    "country": None,
                    "province": None,
                    "city": None,
                    "district": None,
                    "address": None,
                }

            group = grouped_by_clean[clean_name_val]
            if not str(group.get("name") or "").strip():
                group["name"] = name

            v_country = _norm_str_or_none(it.get("country"))
            v_province = _norm_str_or_none(it.get("province"))
            v_city = _norm_str_or_none(it.get("city"))
            v_district = _norm_str_or_none(it.get("district"))
            v_address = _norm_str_or_none(it.get("address"))
            if v_country is not None:
                group["country"] = v_country
            if v_province is not None:
                group["province"] = v_province
            if v_city is not None:
                group["city"] = v_city
            if v_district is not None:
                group["district"] = v_district
            if v_address is not None:
                group["address"] = v_address

            alias_seen = group["alias_seen"]
            aliases = group["aliases"]
            raw = str(it.get("raw_clean_name") or "").strip()
            if raw and raw not in alias_seen:
                alias_seen.add(raw)
                aliases.append(raw)
            if clean_name_val and clean_name_val not in alias_seen:
                alias_seen.add(clean_name_val)
                aliases.append(clean_name_val)

        grouped_items = list(grouped_by_clean.values())
        for item in grouped_items:
            try:
                name_val = str(item.get("name") or "").strip()
                clean_name_val = str(item.get("clean_name") or "").strip()
                if not name_val or not clean_name_val:
                    skipped += 1
                    continue

                aliases_norm = normalize_aliases(item.get("aliases") or [])
                # aliases 需要按文本长度升序，再序列化为 JSON 字符串。
                aliases_sorted = sorted(aliases_norm, key=lambda x: (len(str(x)), str(x)))
                aliases_json = json.dumps(aliases_sorted, ensure_ascii=False) if aliases_sorted else None

                result = upsert_standard_institution(
                    dbw,
                    name=name_val,
                    clean_name=clean_name_val,
                    aliases=aliases_json,
                    is_manual=0,
                    country=item.get("country"),
                    province=item.get("province"),
                    city=item.get("city"),
                    district=item.get("district"),
                    address=item.get("address"),
                )

                if result == "inserted":
                    inserted += 1
                elif result == "updated":
                    updated += 1
                else:
                    skipped += 1
            except Exception as e:
                error += 1
                logger.error("  写入失败 (clean_name=%r): %s", item.get("clean_name"), e, exc_info=True)
    finally:
        try:
            dbw.close()
        except Exception:
            pass

    logger.info("  处理条数: %d", len(grouped_by_clean))
    logger.info("  插入: %d", inserted)
    logger.info("  更新: %d", updated)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误: %d", error)
    logger.info("-" * 60)
    return inserted, updated, skipped, error, len(grouped_by_clean)

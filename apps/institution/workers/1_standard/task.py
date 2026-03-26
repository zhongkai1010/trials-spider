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
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from common.database import DatabaseConfig, SQLiteClient
from database.cfdi_institutions import fetch_cfdi_institutions_all
from database.trials_standard_institutions import (
    fetch_all_standard_institutions,
    update_standard_aliases,
    upsert_standard_institution,
)
from utils.aliases import normalize_aliases, parse_aliases_json
from utils.name_cfdi import clean_name as clean_cfdi_name
from utils.name_cfdi_aliases import split_name_to_aliases


def _entry_key(name: str, raw_clean_name: str) -> tuple[str, str]:
    return (name, raw_clean_name)


def _norm_str_or_none(value: object) -> Optional[str]:
    s = str(value or "").strip()
    return s or None


def _merge_entry_by_key(
    *,
    by_key: Dict[tuple[str, str], dict],
    item: dict,
    overwrite: bool,
) -> None:
    name = str(item.get("name") or "").strip()
    raw_clean_name = str(item.get("raw_clean_name") or "").strip()
    if not name or not raw_clean_name:
        return

    key = _entry_key(name, raw_clean_name)
    if key in by_key and not overwrite:
        return
    by_key[key] = item


def _preprocess_standard_rows_merge_by_clean_name(
    standard_rows: List[dict],
) -> List[dict]:
    """按 clean_name 预处理扩展条目列表, 合并 aliases 并移除多余条目.

    背景:
    - `standard_rows` 是扩展条目列表, 一条标准机构(name/clean_name)会被展开成多个 raw_clean_name 条目.
    - 若存在多个不同 name 共享同一个 clean_name, 写库会产生多条标准机构记录, 影响后续匹配与维护.

    规则:
    - 以同一 clean_name 分组.
    - 选取每组中第一条出现的 name 作为基准 name.
    - 将同组其它 name 的 raw_clean_name 合并到基准 name 的条目中(去重保序).
    - 仅保留基准 name 的条目, 移除同 clean_name 下其它 name 的条目.
    """
    # clean_name -> base_name
    base_name_by_clean: dict[str, str] = {}
    # clean_name -> merged raw_clean_name list (order-preserving)
    merged_aliases_by_clean: dict[str, list[str]] = {}
    # clean_name -> last non-empty location fields (best-effort)
    merged_fields_by_clean: dict[str, dict[str, Optional[str]]] = {}

    for it in standard_rows:
        if not isinstance(it, dict):
            continue
        clean_name_val = str(it.get("clean_name") or "").strip()
        name = str(it.get("name") or "").strip()
        raw = str(it.get("raw_clean_name") or "").strip()
        if not clean_name_val or not name:
            continue

        if clean_name_val not in base_name_by_clean:
            base_name_by_clean[clean_name_val] = name
            merged_aliases_by_clean[clean_name_val] = []
            merged_fields_by_clean[clean_name_val] = {
                "country": None,
                "province": None,
                "city": None,
                "district": None,
                "address": None,
            }

        if raw:
            merged_aliases_by_clean[clean_name_val].append(raw)

        fields = merged_fields_by_clean[clean_name_val]
        v_country = _norm_str_or_none(it.get("country"))
        v_province = _norm_str_or_none(it.get("province"))
        v_city = _norm_str_or_none(it.get("city"))
        v_district = _norm_str_or_none(it.get("district"))
        v_address = _norm_str_or_none(it.get("address"))
        if v_country is not None:
            fields["country"] = v_country
        if v_province is not None:
            fields["province"] = v_province
        if v_city is not None:
            fields["city"] = v_city
        if v_district is not None:
            fields["district"] = v_district
        if v_address is not None:
            fields["address"] = v_address

    # clean_name 分组的 aliases 做去重保序.
    for clean_name_val, aliases in list(merged_aliases_by_clean.items()):
        merged_aliases_by_clean[clean_name_val] = normalize_aliases(aliases + [clean_name_val])

    # 只保留 base_name 的条目, 并把合并后的 raw_clean_name 展开回扩展条目格式.
    by_key: Dict[tuple[str, str], dict] = {}
    for clean_name_val, base_name in base_name_by_clean.items():
        aliases = merged_aliases_by_clean.get(clean_name_val) or []
        fields = merged_fields_by_clean.get(clean_name_val) or {}

        for raw in aliases:
            rr = str(raw or "").strip()
            if not rr:
                continue
            key = _entry_key(base_name, rr)
            if key in by_key:
                continue
            by_key[key] = {
                "name": base_name,
                "clean_name": clean_name_val,
                "raw_clean_name": rr,
                "country": fields.get("country"),
                "province": fields.get("province"),
                "city": fields.get("city"),
                "district": fields.get("district"),
                "address": fields.get("address"),
            }

    return list(by_key.values())


def task_read_db(
    *,
    standard_config,
    logger: logging.Logger,
) -> List[dict]:
    """步骤2：从数据库读取 trials_standard_institutions 并扩展成条目列表。"""

    logger.info("步骤2: 查询 trials_standard_institutions 并扩展条目格式")

    db = SQLiteClient(standard_config.database_path, standard_config)
    try:
        rows = fetch_all_standard_institutions(db)
    finally:
        try:
            db.close()
        except Exception:
            pass

    by_key: Dict[tuple[str, str], dict] = {}

    for r in rows or []:
        name = str(r.get("name") or "").strip()
        if not name:
            continue

        clean_name_val = str(r.get("clean_name") or "").strip() or name
        country = _norm_str_or_none(r.get("country"))
        province = _norm_str_or_none(r.get("province"))
        city = _norm_str_or_none(r.get("city"))
        district = _norm_str_or_none(r.get("district"))
        address = _norm_str_or_none(r.get("address"))

        aliases_list = parse_aliases_json(r.get("aliases"))
        # 与旧逻辑保持一致：保证 clean_name 一定能作为原始 alias 出现。
        aliases_list = normalize_aliases(aliases_list + [clean_name_val])

        for raw_clean_name in aliases_list:
            raw = str(raw_clean_name or "").strip()
            if not raw:
                continue
            key = _entry_key(name, raw)
            if key in by_key:
                continue
            by_key[key] = {
                "name": name,
                "clean_name": clean_name_val,
                "raw_clean_name": raw,
                "country": country,
                "province": province,
                "city": city,
                "district": district,
                "address": address,
            }

    standard_rows = list(by_key.values())
    logger.info("  扩展条目数: %d（去重后）", len(standard_rows))
    logger.info("-" * 60)
    return standard_rows


def task_read_standard_file(
    *,
    standard_config,
    standard_rows: List[dict],
    logger: logging.Logger,
) -> Tuple[List[dict], int]:
    """步骤3：读取 standard_file JSON，并合并扩展条目（不写库）。"""

    logger.info("步骤3: 读取 standard_file 并合并扩展条目格式")
    standard_file = _norm_str_or_none(getattr(standard_config, "standard_file", "")) or ""
    if not standard_file:
        logger.error("  standard_file 为空，请检查 config.ini [institution].standard_file")
        return standard_rows, 1

    if not Path(standard_file).exists():
        logger.warning("  standard_file 不存在，跳过步骤3 合并: %s", standard_file)
        return standard_rows, 0

    try:
        with open(standard_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        logger.error("  读取/解析 standard_file 失败: %s", e, exc_info=True)
        return standard_rows, 1

    if not isinstance(data, list):
        logger.error("  standard_file JSON 格式不正确：期望 list，但实际为 %s", type(data).__name__)
        return standard_rows, 1

    by_key: Dict[tuple[str, str], dict] = {}
    for it in standard_rows:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        raw = str(it.get("raw_clean_name") or "").strip()
        if not name or not raw:
            continue
        by_key[(name, raw)] = it

    logger.info("  standard_file JSON 记录数: %d", len(data))
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        _merge_entry_by_key(by_key=by_key, item=item, overwrite=True)

    standard_rows = list(by_key.values())
    logger.info("  合并后扩展条目数: %d", len(standard_rows))
    logger.info("-" * 60)
    return standard_rows, 0


def task_read_cfdi(
    *,
    standard_config,
    standard_rows: List[dict],
    logger: logging.Logger,
) -> Tuple[List[dict], int]:
    """步骤4：读取 cfdi_institutions 并合并扩展条目（不写库）。"""

    logger.info("步骤4: 读取 cfdi_institutions 并合并扩展条目格式")

    by_key: Dict[tuple[str, str], dict] = {}
    for it in standard_rows:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        raw = str(it.get("raw_clean_name") or "").strip()
        if not name or not raw:
            continue
        by_key[(name, raw)] = it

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


def task_write_db(
    *,
    standard_config,
    standard_rows: List[dict],
    logger: logging.Logger,
) -> Tuple[int, int, int, int, int]:
    """步骤5：写入 trials_standard_institutions（一次性预加载旧数据）。"""

    logger.info("步骤5: 写入 trials_standard_institutions（一次性预加载旧数据）")

    # 关键点: 写库前按 clean_name 合并 aliases, 避免同 clean_name 对应多条标准机构记录.
    standard_rows = _preprocess_standard_rows_merge_by_clean_name(standard_rows)

    dbw = SQLiteClient(standard_config.database_path, standard_config)
    inserted = 0
    updated = 0
    skipped = 0
    error = 0

    names_by_order: List[str] = []
    try:
        existing_rows = fetch_all_standard_institutions(dbw)
        existing_by_name: Dict[str, dict] = {}

        for r in existing_rows or []:
            name = str(r.get("name") or "").strip()
            if not name:
                continue

            is_manual = int(r.get("is_manual") or 0)
            aliases_list_old = parse_aliases_json(r.get("aliases"))
            aliases_norm_old = normalize_aliases(aliases_list_old)
            aliases_json_old_norm = json.dumps(aliases_norm_old, ensure_ascii=False) if aliases_norm_old else None
            existing_by_name[name] = {
                "id": int(r.get("id") or 0),
                "is_manual": is_manual,
                "aliases_json_old": aliases_json_old_norm,
            }

        seen_names: Set[str] = set()
        for it in standard_rows:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name or name in seen_names:
                continue
            seen_names.add(name)
            names_by_order.append(name)

        for name in names_by_order:
            try:
                existing = existing_by_name.get(name)
                # 不再跳过 is_manual=1：尽可能把 aliases 写回（upsert 对字段仍可能受表约束影响）

                alias_order: List[str] = []
                alias_seen: Set[str] = set()
                clean_name_val: str = ""
                country: Optional[str] = None
                province: Optional[str] = None
                city: Optional[str] = None
                district: Optional[str] = None
                address: Optional[str] = None

                for it in standard_rows:
                    if not isinstance(it, dict):
                        continue
                    if str(it.get("name") or "").strip() != name:
                        continue

                    if not clean_name_val:
                        clean_name_val = str(it.get("clean_name") or "").strip()

                    v_country = _norm_str_or_none(it.get("country"))
                    v_province = _norm_str_or_none(it.get("province"))
                    v_city = _norm_str_or_none(it.get("city"))
                    v_district = _norm_str_or_none(it.get("district"))
                    v_address = _norm_str_or_none(it.get("address"))
                    if v_country is not None:
                        country = v_country
                    if v_province is not None:
                        province = v_province
                    if v_city is not None:
                        city = v_city
                    if v_district is not None:
                        district = v_district
                    if v_address is not None:
                        address = v_address

                    raw = str(it.get("raw_clean_name") or "").strip()
                    if not raw or raw in alias_seen:
                        continue
                    alias_seen.add(raw)
                    alias_order.append(raw)

                if clean_name_val and clean_name_val not in alias_seen:
                    alias_seen.add(clean_name_val)
                    alias_order.append(clean_name_val)

                aliases_norm = normalize_aliases(alias_order)
                aliases_json_new = json.dumps(aliases_norm, ensure_ascii=False) if aliases_norm else None
                aliases_json_old = existing.get("aliases_json_old") if existing else None
                aliases_changed = aliases_json_new != aliases_json_old

                result = upsert_standard_institution(
                    dbw,
                    name=name,
                    clean_name=clean_name_val or None,
                    aliases=aliases_json_new,
                    is_manual=0,
                    country=country,
                    province=province,
                    city=city,
                    district=district,
                    address=address,
                )

                if result == "inserted":
                    inserted += 1
                elif result == "updated":
                    updated += 1
                else:
                    skipped += 1

                # upsert 不会更新 aliases，因此无论 upsert 返回何种结果，只要 aliases_changed 且存在 id，
                # 都尝试更新 aliases（包括 is_manual=1 的记录）。
                if aliases_changed and existing is not None:
                    sid = int(existing.get("id") or 0)
                    if sid > 0:
                        update_standard_aliases(
                            dbw,
                            standard_id=sid,
                            aliases_json=aliases_json_new,
                        )
            except Exception as e:
                error += 1
                logger.error("  写入失败 (name=%r): %s", name, e, exc_info=True)
    finally:
        try:
            dbw.close()
        except Exception:
            pass

    logger.info("  处理条数: %d", len(names_by_order))
    logger.info("  插入: %d", inserted)
    logger.info("  更新: %d", updated)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误: %d", error)
    logger.info("-" * 60)
    return inserted, updated, skipped, error, len(names_by_order)


def task_write_standard_file(
    *,
    standard_rows: List[dict],
    standard_file: str,
    logger: logging.Logger,
) -> int:
    """步骤6：直接按扩展条目格式生成 standard_file 并覆盖写入。"""

    logger.info("步骤6: 根据扩展条目生成 standard_file 并覆盖写入")
    standard_file = str(standard_file or "").strip()
    if not standard_file:
        logger.error("  standard_file 为空，请检查 config.ini [institution].standard_file")
        return 1

    by_key: Dict[tuple[str, str], dict] = {}
    for it in standard_rows:
        if not isinstance(it, dict):
            continue
        _merge_entry_by_key(by_key=by_key, item=it, overwrite=True)

    standard_list_sorted = sorted(
        by_key.values(),
        key=lambda x: (str(x.get("name") or ""), str(x.get("raw_clean_name") or "")),
    )

    try:
        output_path = Path(standard_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(standard_list_sorted, f, ensure_ascii=False, indent=2)
        logger.info("  已覆盖写入 standard_file: %s", standard_file)
        logger.info("-" * 60)
        return 0
    except Exception as e:
        logger.error("  生成/写入 standard_file 失败: %s", e, exc_info=True)
        return 1

"""region_standard_flat 表读写与归类写入工具函数。

将各来源的区域数据（country_code / xzqh_mca / dmfw_mca 等）
转换为统一平铺表 region_standard_flat 的插入接口。
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict

from apps.region.constants import (
    COUNTRY_NAME_CHINA,
    TARGET_LEVEL_CITY,
    TARGET_LEVEL_DISTRICT,
    TARGET_LEVEL_PROVINCE,
    TARGET_LEVEL_STREET,
)
from common.database import SQLiteClient


def upsert_region_standard_flat(
    db: SQLiteClient,
    logger: logging.Logger,
    row: Dict[str, Any],
) -> str:
    """根据路径尝试插入 region_unified_flat，若已存在则跳过（不更新）。

    行为约定：
    - 以 (country_name, province_name, city_name, district_name, street_name) 为路径唯一键；
    - 若路径不存在：插入新记录；
    - 若路径已存在：保持已有记录不变，当前写入直接跳过；
    - 允许 (target_name, target_level) 存在多条记录（不同路径）。

    Args:
        db: 打开的 SQLiteClient 实例
        logger: 日志记录器
        row: 统一格式的字典，至少包含：
            - target_level
            - target_name
            - ad_code
            - country_name / province_name / city_name / district_name / street_name
            - full_path
            - search_keywords (list[str] 或 JSON 字符串)
            - iso2_code / iso3_code / postal_code
            - source_type
            - admin_type

    Returns:
        "inserted" 表示成功插入一条新记录；
        "skipped" 表示已存在相同路径或缺少必填字段而跳过。
    """
    target_level = (row.get("target_level") or "").strip()
    target_name = (row.get("target_name") or "").strip()
    if not target_level or not target_name:
        logger.debug("  跳过写入: 缺少 target_level/target_name => %r", row)
        return "skipped"

    ad_code = row.get("ad_code") or ""
    country_name = row.get("country_name") or ""
    province_name = row.get("province_name") or ""
    city_name = row.get("city_name") or ""
    district_name = row.get("district_name") or ""
    street_name = row.get("street_name") or ""
    full_path = row.get("full_path") or ""
    search_keywords = row.get("search_keywords") or []
    # 统一存为 JSON 字符串，既支持 list[str] 也支持已是 JSON 字符串的情况
    if isinstance(search_keywords, str):
        search_keywords_json = search_keywords
    else:
        search_keywords_json = json.dumps(search_keywords, ensure_ascii=False)
    iso2_code = row.get("iso2_code") or ""
    iso3_code = row.get("iso3_code") or ""
    postal_code = row.get("postal_code") or ""
    source_type = row.get("source_type") or ""
    admin_type = row.get("admin_type") or ""

    sql = """
    INSERT INTO region_standard_flat (
        target_name,
        target_level,
        ad_code,
        country_name,
        province_name,
        city_name,
        district_name,
        street_name,
        full_path,
        search_keywords,
        iso2_code,
        iso3_code,
        postal_code,
        source_type,
        admin_type
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(country_name, province_name, city_name, district_name, street_name) DO NOTHING
    """
    cursor = db.execute(
        sql,
        (
            target_name,
            target_level,
            ad_code,
            country_name,
            province_name,
            city_name,
            district_name,
            street_name,
            full_path,
            search_keywords_json,
            iso2_code,
            iso3_code,
            postal_code,
            source_type,
            admin_type,
        ),
    )

    # 插入成功返回 inserted，路径冲突（已存在）返回 skipped
    return "inserted" if (cursor.rowcount == 1) else "skipped"


def get_region_standard_flat_id_by_path(
    db: SQLiteClient,
    *,
    country_name: str,
    province_name: str,
    city_name: str,
    district_name: str,
    street_name: str,
) -> int | None:
    """根据路径查询 region_standard_flat 的 id, 若不存在返回 None."""
    rows = db.query(
        """
        SELECT id
        FROM region_standard_flat
        WHERE country_name = ?
          AND province_name = ?
          AND city_name = ?
          AND district_name = ?
          AND street_name = ?
        LIMIT 1
        """,
        (country_name, province_name, city_name, district_name, street_name),
    )
    if not rows:
        return None
    return rows[0]["id"]


def get_region_standard_flat_id_by_target_level_path(
    db: SQLiteClient,
    *,
    target_level: str,
    country_name: str = COUNTRY_NAME_CHINA,
    province_name: str,
    city_name: str,
    district_name: str,
    street_name: str,
) -> int | None:
    """按 target_level 的路径规则查询 region_standard_flat 的 id。

    Args:
        db: 打开的 SQLiteClient 实例。
        target_level: 目标层级，支持 province/city/district/street。
        country_name: 国家名称，默认中国。
        province_name: 省名称。
        city_name: 市名称。
        district_name: 区县名称。
        street_name: 街道名称。

    Returns:
        匹配行的 id；无匹配时返回 None。
    """
    if target_level == TARGET_LEVEL_PROVINCE:
        sql = """
        SELECT id
        FROM region_standard_flat
        WHERE country_name = ?
          AND target_level = ?
          AND province_name = ?
        LIMIT 1
        """
        params = (country_name, target_level, province_name)
    elif target_level == TARGET_LEVEL_CITY:
        sql = """
        SELECT id
        FROM region_standard_flat
        WHERE country_name = ?
          AND target_level = ?
          AND province_name = ?
          AND city_name = ?
        LIMIT 1
        """
        params = (country_name, target_level, province_name, city_name)
    elif target_level == TARGET_LEVEL_DISTRICT:
        sql = """
        SELECT id
        FROM region_standard_flat
        WHERE country_name = ?
          AND target_level = ?
          AND province_name = ?
          AND city_name = ?
          AND district_name = ?
        LIMIT 1
        """
        params = (country_name, target_level, province_name, city_name, district_name)
    elif target_level == TARGET_LEVEL_STREET:
        sql = """
        SELECT id
        FROM region_standard_flat
        WHERE country_name = ?
          AND target_level = ?
          AND province_name = ?
          AND city_name = ?
          AND district_name = ?
          AND street_name = ?
        LIMIT 1
        """
        params = (
            country_name,
            target_level,
            province_name,
            city_name,
            district_name,
            street_name,
        )
    else:
        return None

    rows = db.query(sql, params)
    if not rows:
        return None
    return rows[0]["id"]


def update_region_standard_flat_code_and_type(
    db: SQLiteClient,
    *,
    row_id: int,
    ad_code: str,
    admin_type: str,
) -> None:
    """根据主键 id 更新 region_standard_flat 的 ad_code 和 admin_type 字段。"""
    db.execute(
        """
        UPDATE region_standard_flat
        SET ad_code = ?, admin_type = ?
        WHERE id = ?
        """,
        (ad_code, admin_type, row_id),
    )


def iter_region_standard_flat_city_and_district(
    db: SQLiteClient,
) -> list[Dict[str, Any]]:
    """返回 target_level 为 city/district 的所有行，用于后续反查邮编。

    仅返回与邮编更新相关的字段:
    - id
    - target_level
    - province_name
    - city_name
    - district_name
    """
    sql = """
    SELECT id, target_level, province_name, city_name, district_name
    FROM region_standard_flat
    WHERE target_level IN ('city', 'district')
    """
    return db.query(sql)


def update_region_standard_flat_postal_code(
    db: SQLiteClient,
    *,
    row_id: int,
    postal_code: str,
) -> None:
    """根据主键 id 更新 region_standard_flat 的 postal_code 字段（仅设置为非空值）。"""
    if not postal_code:
        return
    db.execute(
        """
        UPDATE region_standard_flat
        SET postal_code = ?
        WHERE id = ?
        """,
        (postal_code, row_id),
    )


def get_all_region_standard_flat_rows(db: SQLiteClient) -> list[Dict[str, Any]]:
    """查询 region_standard_flat 全量数据，返回用于生成 address.json 的行列表。"""
    sql = """
    SELECT
        id,
        target_name,
        target_level,
        ad_code,
        country_name,
        province_name,
        city_name,
        district_name,
        street_name,
        full_path,
        search_keywords,
        iso2_code,
        iso3_code,
        postal_code,
        source_type,
        admin_type
    FROM region_standard_flat
    ORDER BY country_name, province_name, city_name, district_name, street_name, target_level, target_name
    """
    return db.query(sql)

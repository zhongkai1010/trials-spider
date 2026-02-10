"""trials_benchmark_institutions 表：查询与 upsert。

约定：
- aliases_cn / aliases_en 字段存放 JSON 字符串数组，例如：["北京协和医院","协和医院"]。
- 本模块不负责处理 aliases 的 JSON（解析/合并/去重）；aliases 字段由调用方自行处理后传入。
"""

from __future__ import annotations

import json
from typing import Any, Optional

from common.database import SQLiteClient

_TABLE = "trials_benchmark_institutions"


def _to_str_or_none(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _escape_like(value: str) -> str:
    """转义 LIKE 模式中的特殊字符（%/_/\\）。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def alias_cn_exists_in_any_row(db: SQLiteClient, *, alias_cn: str) -> bool:
    """检查某个中文名称是否已存在于任意行的 aliases_cn（JSON 数组字符串）中。

    说明：
    - 采用 LIKE 查询 `"xxx"` 子串的方式避免把 `xx` 匹配到 `xxxx`。
    - 不解析 JSON（仅字符串匹配），要求 aliases_cn 以标准 JSON 双引号存储。
    """
    a = (alias_cn or "").strip()
    if not a:
        return False

    quoted = json.dumps(a, ensure_ascii=False)  # 形如 "\"机构名\""（外层含双引号）
    pattern = f"%{_escape_like(quoted)}%"
    rows = db.query(
        f"""
        SELECT 1
        FROM {_TABLE}
        WHERE aliases_cn LIKE ? ESCAPE '\\'
        LIMIT 1
        """,
        (pattern,),
    )
    return bool(rows)


def upsert_trials_benchmark_institution_cn(
    db: SQLiteClient,
    *,
    name_cn: str,
    aliases_cn: Optional[str] = None,
    is_manual: int = 0,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
) -> bool:
    """按 name_cn upsert 写入 trials_benchmark_institutions（ON CONFLICT）。

    - 若 name_cn 已存在：
      - aliases_cn：若传入非空则覆盖写入；若传入空则保留原值
      - country/province/city/district/address 仅在原字段为空时补写
    - 若不存在：插入新行

    Returns:
        bool: 操作是否成功（name_cn 为空时返回 False）
    """
    n = (name_cn or "").strip()
    if not n:
        return False

    aliases_cn_value = _to_str_or_none(aliases_cn)
    is_manual_value = 1 if int(is_manual) == 1 else 0

    c = _to_str_or_none(country)
    p = _to_str_or_none(province)
    ci = _to_str_or_none(city)
    d = _to_str_or_none(district)
    a = _to_str_or_none(address)

    # 说明：使用 ON CONFLICT(name_cn) 做 upsert；
    # - name_cn 为唯一键，不在 UPDATE 子句中修改（即使 is_manual=0 也不会更新 name_cn）
    # - 当 is_manual=1 时，不覆盖 country/province/city/district/address（手动维护优先）
    # - 当 is_manual=0 时，地区/地址字段只在“现有值为空”时补写，不覆盖已有信息。
    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name_cn, aliases_cn,
            country, province, city, district, address,
            is_manual,
            updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(name_cn) DO UPDATE SET
            aliases_cn = COALESCE(
                NULLIF(TRIM(excluded.aliases_cn), ''),
                {_TABLE}.aliases_cn
            ),
            country = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.country
                ELSE COALESCE(NULLIF(TRIM({_TABLE}.country), ''), NULLIF(TRIM(excluded.country), ''))
            END,
            province = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.province
                ELSE COALESCE(NULLIF(TRIM({_TABLE}.province), ''), NULLIF(TRIM(excluded.province), ''))
            END,
            city = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.city
                ELSE COALESCE(NULLIF(TRIM({_TABLE}.city), ''), NULLIF(TRIM(excluded.city), ''))
            END,
            district = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.district
                ELSE COALESCE(NULLIF(TRIM({_TABLE}.district), ''), NULLIF(TRIM(excluded.district), ''))
            END,
            address = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.address
                ELSE COALESCE(NULLIF(TRIM({_TABLE}.address), ''), NULLIF(TRIM(excluded.address), ''))
            END,
            is_manual = CASE
                WHEN {_TABLE}.is_manual = 1 OR excluded.is_manual = 1 THEN 1
                ELSE 0
            END,
            updated_at = datetime('now')
        """,
        (n, aliases_cn_value, c, p, ci, d, a, is_manual_value),
    )
    return True


def get_aliases_cn_json_by_name_cn(db: SQLiteClient, *, name_cn: str) -> str | None:
    """读取指定 name_cn 的现有 aliases_cn JSON 字符串（不解析 JSON）。"""
    n = (name_cn or "").strip()
    if not n:
        return None
    rows = db.query(
        f"""
        SELECT aliases_cn
        FROM {_TABLE}
        WHERE name_cn = ?
        ORDER BY id
        LIMIT 1
        """,
        (n,),
    )
    if not rows:
        return None
    v = rows[0].get("aliases_cn")
    if v is None:
        return None
    s = str(v).strip()
    return s or None

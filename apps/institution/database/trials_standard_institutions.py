"""trials_standard_institutions 表：查询与写入。

约定：
- aliases 字段存放 JSON 字符串数组，例如：["北京协和医院","协和医院"]。
- 本模块不负责处理 aliases 的 JSON（解析/合并/去重）；aliases 字段由调用方自行处理后传入。
"""

from __future__ import annotations

import json
from typing import Optional

from common.database import SQLiteClient
from common.str_utils import val

_TABLE = "trials_standard_institutions"


def name_exists(db: SQLiteClient, *, name: str) -> bool:
    """检查 name 是否已存在于 trials_standard_institutions 表中。"""
    n = (name or "").strip()
    if not n:
        return False

    rows = db.query(
        f"SELECT 1 FROM {_TABLE} WHERE name = ? LIMIT 1",
        (n,),
    )
    return bool(rows)


def upsert_standard_institution(
    db: SQLiteClient,
    *,
    name: str,
    clean_name: Optional[str] = None,
    aliases: Optional[str] = None,
    is_manual: int = 0,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_sync: int = 0,
) -> str:
    """插入或更新 trials_standard_institutions（按 name + clean_name 唯一）。

    使用 INSERT ... ON CONFLICT(name, clean_name) DO UPDATE：
    - 若 (name, clean_name) 不存在：插入新记录。
    - 若 (name, clean_name) 已存在且 is_manual=0：仅更新 province、city、district、address、updated_at。
    - 若 (name, clean_name) 已存在且 is_manual=1：不更新，视为跳过。

    Returns:
        "inserted" | "updated" | "skipped"：插入 / 更新了省市区 / 因 is_manual=1 未更新
    """
    n = (name or "").strip()
    cn = (clean_name or "").strip()
    if not n:
        return "skipped"

    existed = bool(
        db.query(
            f"SELECT 1 FROM {_TABLE} WHERE name = ? AND clean_name = ? LIMIT 1",
            (n, val(cn)),
        )
    )
    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name, clean_name, aliases,
            country, province, city, district, address,
            is_manual, is_sync,
            updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(name, clean_name) DO UPDATE SET
            aliases = excluded.aliases,
            province = excluded.province,
            city = excluded.city,
            district = excluded.district,
            address = excluded.address,
            updated_at = datetime('now')
        WHERE {_TABLE}.is_manual = 0
        """,
        (
            n,
            val(cn),
            val(aliases),
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            1 if int(is_manual) == 1 else 0,
            1 if int(is_sync) == 1 else 0,
        ),
    )
    rows = db.query("SELECT changes() AS n")
    changes = (rows[0]["n"] if rows else 0) or 0
    if changes == 0:
        return "skipped"
    return "updated" if existed else "inserted"


def get_by_name(db: SQLiteClient, *, name: str) -> Optional[dict]:
    """按 name 查询 trials_standard_institutions 中的一条记录（含 id、is_manual 等）。"""
    n = (name or "").strip()
    if not n:
        return None
    rows = db.query(
        f"SELECT id, name, is_manual, province, city, district, address FROM {_TABLE} WHERE name = ? LIMIT 1",
        (n,),
    )
    return rows[0] if rows else None


def get_standard_by_alias(
    db: SQLiteClient,
    *,
    alias: str,
) -> Optional[dict]:
    """按 aliases 字段模糊匹配查询一条标准机构记录。

    使用 SQL LIKE 在 aliases 字段中查找包含指定别名的记录。
    返回字段包含 id、clean_name、aliases、country、province、city、district、address。
    """
    n = (alias or "").strip()
    if not n:
        return None

    rows = db.query(
        f"""
        SELECT
            id,
            clean_name,
            aliases,
            country,
            province,
            city,
            district,
            address
        FROM {_TABLE}
        WHERE aliases LIKE ?
        LIMIT 1
        """,
        (f"%{n}%",),
    )
    return rows[0] if rows else None


def update_standard_aliases(
    db: SQLiteClient,
    *,
    standard_id: int,
    aliases_json: Optional[str],
    auto_commit: bool = True,
) -> None:
    """按 id 更新 trials_standard_institutions 的 aliases 字段。

    调用方负责构造去重后的 JSON 字符串。

    Args:
        db: SQLite 客户端
        standard_id: 标准机构主键
        aliases_json: 去重后的 aliases JSON 字符串
        auto_commit: 为 False 时仅执行 UPDATE，由调用方在同一连接上 commit/rollback
    """
    sql = f"""
        UPDATE {_TABLE}
        SET aliases = ?,
            updated_at = datetime('now')
        WHERE id = ?
        """
    params = (aliases_json, standard_id)
    if auto_commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)


def get_standard_aliases_by_id(db: SQLiteClient, *, standard_id: int) -> Optional[str]:
    """按 id 查询 trials_standard_institutions 的 aliases 原始 JSON 字符串。"""
    if standard_id <= 0:
        return None
    rows = db.query(
        f"SELECT aliases FROM {_TABLE} WHERE id = ? LIMIT 1",
        (standard_id,),
    )
    if not rows:
        return None
    aliases_raw = rows[0].get("aliases")
    if aliases_raw is None:
        return None
    return str(aliases_raw)


def get_standard_by_id(
    db: SQLiteClient,
    *,
    standard_id: int,
) -> Optional[dict]:
    """按 id 查询 trials_standard_institutions, 返回 cn_classification 需要的字段。"""
    if standard_id <= 0:
        return None
    rows = db.query(
        f"""
        SELECT
            id,
            clean_name,
            aliases,
            country,
            province,
            city,
            district,
            address
        FROM {_TABLE}
        WHERE id = ?
        LIMIT 1
        """,
        (standard_id,),
    )
    return rows[0] if rows else None


def find_address_by_clean_name(
    db: SQLiteClient,
    clean_name: str,
) -> Optional[dict]:
    """按 clean_name 查询 trials_standard_institutions 中的省市区信息。

    Args:
        db: SQLite 客户端对象
        clean_name: 清洗后的名称

    Returns:
        包含 province, city, district 的字典，未找到返回 None
    """
    n = (clean_name or "").strip()
    if not n:
        return None

    rows = db.query(
        f"""
        SELECT province, city, district
        FROM {_TABLE}
        WHERE clean_name = ?
        LIMIT 1
        """,
        (n,),
    )
    if rows:
        return rows[0]
    return None


def fetch_all_standard_institutions(db: SQLiteClient) -> list[dict]:
    """获取 trials_standard_institutions 表的全量记录（供标准表初始化等场景使用）。"""
    return db.query(
        f"""
        SELECT
            id,
            name,
            clean_name,
            aliases,
            country,
            province,
            city,
            district,
            address,
            is_manual
        FROM {_TABLE}
        """
    )


def fetch_standards_by_id_map(db: SQLiteClient) -> dict[int, dict]:
    """加载 trials_standard_institutions 全表，以主键 id 为键建立字典（供内存查找）。"""
    rows = fetch_all_standard_institutions(db) or []
    out: dict[int, dict] = {}
    for r in rows:
        rid = r.get("id")
        if rid is None:
            continue
        try:
            out[int(rid)] = dict(r)
        except (TypeError, ValueError):
            continue
    return out


def fetch_all_standard_clean_names(db: SQLiteClient) -> list[str]:
    """获取 trials_standard_institutions 中所有可用于匹配的名称集合（去重、去空白）。

    当前包含：
    - clean_name
    - aliases（JSON 字符串数组）
    """
    pairs = fetch_all_standard_names_with_region_and_id(db)
    seen: set[str] = set()
    result: list[str] = []
    for _, _, _, _, name in pairs:
        if name in seen:
            continue
        seen.add(name)
        result.append(name)
    return result


def fetch_all_standard_names_with_region_and_id(
    db: SQLiteClient,
) -> list[tuple[int, str, str, str, str]]:
    """获取 trials_standard_institutions 中所有可用于匹配的名称集合（带 id 与省市区）。

    Returns:
        list[tuple[int, str, str, str, str]]:
            (standard_id, province, city, district, name)
            其中 province/city/district 为空字符串表示未知/未填写。
    """
    rows = db.query(
        f"""
        SELECT id, province, city, district, clean_name, aliases
        FROM {_TABLE}
        """,
    )
    seen: set[tuple[int, str, str, str, str]] = set()
    result: list[tuple[int, str, str, str, str]] = []

    for r in rows or []:
        raw_id = r.get("id")
        sid = int(raw_id) if raw_id is not None else 0
        province = str(r.get("province") or "").strip()
        city = str(r.get("city") or "").strip()
        district = str(r.get("district") or "").strip()

        # clean_name
        s = str(r.get("clean_name") or "").strip()
        if s:
            key = (sid, province, city, district, s)
            if key not in seen:
                seen.add(key)
                result.append(key)

        # aliases: JSON array string
        aliases_raw = str(r.get("aliases") or "").strip()
        if not aliases_raw:
            continue
        try:
            parsed = json.loads(aliases_raw)
        except Exception:
            continue
        if not isinstance(parsed, list):
            continue
        for a in parsed:
            if not isinstance(a, str):
                continue
            aa = a.strip()
            if not aa:
                continue
            key = (sid, province, city, district, aa)
            if key in seen:
                continue
            seen.add(key)
            result.append(key)

    return result


def fetch_all_standard_for_cn_match(
    db: SQLiteClient,
) -> list[dict[str, object]]:
    """为 cn_match 预加载 trials_standard_institutions，按 aliases 展开。

    每条标准机构记录按 aliases 数组展开：aliases 每项作为 raw_clean_name，
    name、clean_name、country、province、city、district、address 来自表中原值。

    例如 aliases=["四川省医学科学院","四川省医学科学院·四川省人民医院","四川省人民医院"]
    则输出 3 条，仅 raw_clean_name 不同，其余字段相同。

    返回格式：
        {name, clean_name, raw_clean_name, country, province, city, district, address}
    """
    rows = db.query(
        f"""
        SELECT
            name,
            clean_name,
            aliases,
            country,
            province,
            city,
            district,
            address
        FROM {_TABLE}
        """,
    )
    result: list[dict[str, object]] = []
    for r in rows or []:
        name = str(r.get("name") or "").strip()
        clean_name = str(r.get("clean_name") or "").strip()
        country = str(r.get("country") or "").strip() or None
        province = str(r.get("province") or "").strip() or None
        city = str(r.get("city") or "").strip() or None
        district = str(r.get("district") or "").strip() or None
        address = str(r.get("address") or "").strip() or None

        aliases_raw = r.get("aliases")
        raw_str = "" if aliases_raw is None else str(aliases_raw).strip()
        aliases_list: list[str] = []
        if raw_str:
            try:
                parsed = json.loads(raw_str)
                if isinstance(parsed, list):
                    aliases_list = [str(a).strip() for a in parsed if isinstance(a, str)]
            except Exception as e:
                raise ValueError(f"aliases JSON 解析失败 (name={name!r}): {e}") from e

        for raw_clean_name in aliases_list:
            if not raw_clean_name:
                continue
            result.append(
                {
                    "name": name,
                    "clean_name": clean_name,
                    "raw_clean_name": raw_clean_name,
                    "country": country,
                    "province": province,
                    "city": city,
                    "district": district,
                    "address": address,
                }
            )
    return result


def _parse_aliases_safe(aliases_raw: object) -> list[str]:
    """解析 aliases JSON 为 list[str]，失败时返回 []。"""
    if aliases_raw is None or aliases_raw == "":
        return []
    raw_str = str(aliases_raw).strip()
    if not raw_str:
        return []
    try:
        parsed = json.loads(raw_str)
        if isinstance(parsed, list):
            return [str(a).strip() for a in parsed if isinstance(a, str)]
    except Exception:
        pass
    return []


def merge_duplicates_by_clean_name(db: SQLiteClient) -> dict[str, int]:
    """按 clean_name 分组合并重复记录。

    规则：相同 clean_name 的记录若 >=2 条，取 created_at 最近的一条为主，
    合并该组所有 aliases 并更新为主记录，再删除其余记录。

    Returns:
        merged: 合并的分组数
        deleted: 删除的重复记录数
    """
    rows = db.query(
        f"""
        SELECT id, clean_name, aliases, created_at
        FROM {_TABLE}
        WHERE clean_name IS NOT NULL AND TRIM(clean_name) != ''
        ORDER BY clean_name, created_at DESC
        """,
    )
    # 按 clean_name 分组，每组按 created_at 降序（最近在前）
    groups: dict[str, list[dict]] = {}
    for r in rows or []:
        cn = str(r.get("clean_name") or "").strip()
        if not cn:
            continue
        if cn not in groups:
            groups[cn] = []
        groups[cn].append(dict(r))

    merged = 0
    deleted = 0
    for clean_name, group_rows in groups.items():
        if len(group_rows) < 2:
            continue
        main = group_rows[0]
        main_id = main["id"]
        others = group_rows[1:]

        all_aliases: set[str] = set()
        for r in group_rows:
            parsed = _parse_aliases_safe(r.get("aliases"))
            for a in parsed:
                if a:
                    all_aliases.add(a)

        merged_json = json.dumps(sorted(all_aliases), ensure_ascii=False) if all_aliases else None
        db.execute_and_commit(
            f"UPDATE {_TABLE} SET aliases = ?, updated_at = datetime('now') WHERE id = ?",
            (merged_json, main_id),
        )
        merged += 1

        for r in others:
            db.execute_and_commit(f"DELETE FROM {_TABLE} WHERE id = ?", (r["id"],))
            deleted += 1

    return {"merged": merged, "deleted": deleted}

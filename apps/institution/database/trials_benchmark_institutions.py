"""trials_benchmark_institutions 表：查询与写入。

约定：
- aliases 字段存放 JSON 字符串数组，例如：["北京协和医院","协和医院"]。
- 本模块不负责处理 aliases 的 JSON（解析/合并/去重）；aliases 字段由调用方自行处理后传入。
"""

from __future__ import annotations

from typing import Optional

from common.database import SQLiteClient
from common.str_utils import val

_TABLE = "trials_benchmark_institutions"


def name_exists(db: SQLiteClient, *, name: str) -> bool:
    """检查 name 是否已存在于 trials_benchmark_institutions 表中。"""
    n = (name or "").strip()
    if not n:
        return False

    rows = db.query(
        f"SELECT 1 FROM {_TABLE} WHERE name = ? LIMIT 1",
        (n,),
    )
    return bool(rows)


def insert_benchmark_institution(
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
) -> bool:
    """插入一条记录到 trials_benchmark_institutions。

    调用前应先通过 name_exists 判断是否存在，存在则跳过。

    Returns:
        bool: 操作是否成功（name 为空时返回 False）
    """
    n = (name or "").strip()
    if not n:
        return False

    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name, clean_name, aliases,
            country, province, city, district, address,
            is_manual,
            updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            n,
            val(clean_name),
            val(aliases),
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            1 if int(is_manual) == 1 else 0,
        ),
    )
    return True


def find_matching_benchmark(
    db: SQLiteClient,
    clean_name: str,
) -> Optional[dict]:
    """按 clean_name 在 trials_benchmark_institutions 中匹配记录。

    匹配规则（按优先级）：
    1. clean_name 完全匹配
    2. name 完全匹配
    3. aliases JSON 数组中包含该 clean_name

    Args:
        db: SQLite 客户端对象
        clean_name: 待匹配的清洗后名称

    Returns:
        匹配到的记录字典（含 clean_name），未找到返回 None
    """
    n = (clean_name or "").strip()
    if not n:
        return None

    # 1. clean_name 完全匹配
    rows = db.query(
        f"SELECT clean_name FROM {_TABLE} WHERE clean_name = ? LIMIT 1",
        (n,),
    )
    if rows:
        return rows[0]

    # 2. name 完全匹配
    rows = db.query(
        f"SELECT clean_name FROM {_TABLE} WHERE name = ? LIMIT 1",
        (n,),
    )
    if rows:
        return rows[0]

    # 3. aliases JSON 数组中包含该 clean_name
    # aliases 格式为 JSON 数组，如 '["别名1","别名2"]'
    # 使用 LIKE 做初步筛选，再用 instr 精确匹配带引号的值
    like_pattern = f'%"{n}"%'
    rows = db.query(
        f"""
        SELECT clean_name FROM {_TABLE}
        WHERE aliases IS NOT NULL
          AND aliases LIKE ?
        LIMIT 1
        """,
        (like_pattern,),
    )
    if rows:
        return rows[0]

    return None


def find_address_by_clean_name(
    db: SQLiteClient,
    clean_name: str,
) -> Optional[dict]:
    """按 clean_name 查询 trials_benchmark_institutions 中的省市区信息。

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

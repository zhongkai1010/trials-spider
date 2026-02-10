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

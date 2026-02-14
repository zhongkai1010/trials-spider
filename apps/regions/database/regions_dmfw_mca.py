"""regions_dmfw_mca 表读写.

表结构见 db.create_regions_dmfw_mca_table: code, level, type, province, city, district, street.
唯一约束仅 code（db 中 code TEXT UNIQUE + idx_regions_dmfw_mca_code），code 已存在则跳过写入.
"""

from typing import Any, Dict, List, Set

from common.database import SQLiteClient

_INSERT_SQL = """
INSERT OR IGNORE INTO regions_dmfw_mca (code, level, type, province, city, district, street)
VALUES (?, ?, ?, ?, ?, ?, ?)
"""


def get_rows_by_level(db: SQLiteClient, level: int) -> List[Dict[str, Any]]:
    """按 level 查询 regions_dmfw_mca，返回 code、province、city、district、street。"""
    db.execute(
        "SELECT code, province, city, district, street FROM regions_dmfw_mca WHERE level = ?",
        (str(level),),
    )
    rows = db.cursor.fetchall() if getattr(db, "cursor", None) else []
    return [
        {
            "code": r[0] or "",
            "province": r[1] or "",
            "city": r[2] or "",
            "district": r[3] or "",
            "street": r[4] or "",
        }
        for r in rows
    ]


def insert_regions_dmfw_mca_many(db: SQLiteClient, rows: List[Dict[str, Any]]) -> int:
    """批量插入 regions_dmfw_mca。依赖表唯一约束仅 code（见 db.py）。

    - 本批内按 code 去重，保留每条 code 首次出现。
    - 表中已存在的 code 由 INSERT OR IGNORE 跳过。
    - 返回实际插入条数。
    """
    if not rows:
        return 0
    seen: Set[str] = set()
    deduped: List[Dict[str, Any]] = []
    for r in rows:
        code = r.get("code")
        code_str = (code if code is not None else "").strip()
        if code_str in seen:
            continue
        seen.add(code_str)
        deduped.append(r)

    params = []
    for r in deduped:
        level_val = r.get("level")
        level_str = str(level_val) if level_val is not None else ""
        params.append(
            (
                (r.get("code") or ""),
                level_str,
                (r.get("type") or ""),
                (r.get("province") or ""),
                (r.get("city") or ""),
                (r.get("district") or ""),
                (r.get("street") or ""),
            )
        )
    db.executemany(_INSERT_SQL, params)
    db.commit()
    return db.cursor.rowcount if getattr(db, "cursor", None) else 0

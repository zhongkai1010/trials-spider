"""cde_chemical_drug 表：化学药品目录列表与详情写入。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock

_LIST_UPSERT_SQL = """
INSERT INTO cde_chemical_drug (
    id_code, approval_number, drug_name, dosage_form, strength,
    is_reference_listed, approval_date, manufacturer, marketing_authorization_holder,
    is_sync, is_downloaded
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(id_code) DO UPDATE SET
    approval_number = excluded.approval_number,
    drug_name = excluded.drug_name,
    dosage_form = excluded.dosage_form,
    strength = excluded.strength,
    is_reference_listed = excluded.is_reference_listed,
    approval_date = excluded.approval_date,
    manufacturer = excluded.manufacturer,
    marketing_authorization_holder = excluded.marketing_authorization_holder,
    is_sync = excluded.is_sync,
    is_downloaded = CASE WHEN cde_chemical_drug.is_downloaded = 1 THEN 1 ELSE excluded.is_downloaded END,
    updated_at = CURRENT_TIMESTAMP
"""


def _list_row_from_record(rec: Dict[str, Any]) -> tuple | None:
    """从 getList 单条 ``records`` 映射为列表入库元组。依赖 list.js 字段名。"""
    id_code = (rec.get("idCode") or rec.get("idcode") or "").strip()
    if not id_code:
        return None
    return (
        id_code,
        (rec.get("pzwh") or "").strip(),
        (rec.get("ypmc") or "").strip(),
        (rec.get("jx") or "").strip(),
        (rec.get("gg") or "").strip(),
        (rec.get("cbzj") or "").strip(),
        (rec.get("scpzrq") or "").strip(),
        (rec.get("sccs") or "").strip(),
        (rec.get("ssxkzcyr") or "").strip(),
        0,
        0,
    )


def upsert_cde_chemical_drug_list_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
) -> Tuple[int, int]:
    """按 ``id_code`` 批量插入或更新列表页字段；已下载详情的行不将 ``is_downloaded`` 回写为 0。

    Returns:
        ``(written, skipped)``：written 为成功写入条数；skipped 为缺 ``id_code`` 等无效条数。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for rec in records:
            row = _list_row_from_record(rec)
            if row is None:
                skipped += 1
                continue
            db.execute(_LIST_UPSERT_SQL, row)
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_chemical_drug_list_batch")
    return written, skipped


_DETAIL_UPDATE_SQL = """
UPDATE cde_chemical_drug SET
    active_ingredient = ?,
    active_ingredient_en = ?,
    drug_name = ?,
    drug_name_en = ?,
    product_name = ?,
    product_name_en = ?,
    dosage_form = ?,
    route_of_administration = ?,
    strength = ?,
    is_reference_listed = ?,
    atc_code = ?,
    approval_number = ?,
    approval_date = ?,
    marketing_authorization_holder = ?,
    manufacturer = ?,
    marketing_status = ?,
    inclusion_category = ?,
    package_insert = ?,
    review_report = ?,
    is_downloaded = 1,
    updated_at = CURRENT_TIMESTAMP
WHERE id_code = ?
"""


def detail_row_tuple(id_code: str, fields: Dict[str, str]) -> tuple:
    """将 ``extract_drug_detail_fields`` 返回的中文键字典转为 UPDATE 参数元组。"""
    g = fields.get

    def _s(key: str) -> str:
        v = g(key)
        return (v or "").strip()

    return (
        _s("活性成分"),
        _s("活性成分（英文）"),
        _s("药品名称"),
        _s("药品名称（英文）"),
        _s("商品名"),
        _s("商品名（英文）"),
        _s("剂型"),
        _s("给药途径"),
        _s("规格"),
        _s("参比制剂"),
        _s("ATC代码"),
        _s("批准文号/注册证号"),
        _s("批准日期"),
        _s("上市许可持有人"),
        _s("生产厂商"),
        _s("上市销售状况"),
        _s("收录类别"),
        _s("说明书"),
        _s("审评报告"),
        id_code,
    )


_MARK_DOWNLOADED_SQL = """
UPDATE cde_chemical_drug SET is_downloaded = 1, updated_at = CURRENT_TIMESTAMP
WHERE id_code = ?
"""


def mark_cde_chemical_drug_downloaded(db: SQLiteClient, id_code: str) -> Tuple[int, int]:
    """HTML 已落盘时将 ``is_downloaded`` 置为 1（不修改其它详情列）。

    Returns:
        (1, 0) 若更新到一行；(0, 1) 若无匹配 ``id_code``
    """
    key = (id_code or "").strip()
    if not key:
        return (0, 1)

    def _op() -> None:
        db.execute(_MARK_DOWNLOADED_SQL, (key,))
        db.commit()

    retry_on_database_lock(_op, "mark_cde_chemical_drug_downloaded")
    rows = db.cursor.rowcount
    return (1, 0) if rows > 0 else (0, 1)


def update_cde_chemical_drug_detail(db: SQLiteClient, id_code: str, fields: Dict[str, str]) -> Tuple[int, int]:
    """按 ``id_code`` 更新详情字段并置 ``is_downloaded=1``。

    Returns:
        (updated, skipped) updated 为 1 表示更新成功，0 表示无此行
    """
    params = detail_row_tuple(id_code, fields)

    def _op() -> None:
        db.execute(_DETAIL_UPDATE_SQL, params)
        db.commit()

    retry_on_database_lock(_op, "update_cde_chemical_drug_detail")
    rows = db.cursor.rowcount
    return (1, 0) if rows > 0 else (0, 1)


def count_cde_chemical_drug_pending_details(db: SQLiteClient) -> int:
    """``is_downloaded = 0`` 的条数（待抓详情）。"""
    rows = db.query("SELECT COUNT(*) AS c FROM cde_chemical_drug WHERE is_downloaded = 0")
    if not rows:
        return 0
    return int(rows[0].get("c") or 0)


def fetch_id_codes_pending_details(
    db: SQLiteClient,
    *,
    offset: int,
    limit: int,
) -> List[str]:
    """按 ``id`` 升序分页取待处理 ``id_code``。"""
    sql = """
    SELECT id_code FROM cde_chemical_drug
    WHERE is_downloaded = 0
    ORDER BY id ASC
    LIMIT ? OFFSET ?
    """
    rows = db.query(sql, (limit, offset))
    return [str(r["id_code"]) for r in rows if r.get("id_code")]

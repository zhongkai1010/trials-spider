"""cde_market_drug 表：上市后变更公示列表写入，acceptid_code 已存在则跳过。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _first_str(record: Dict[str, Any], keys: tuple[str, ...]) -> str:
    """按候选键顺序取第一个非空字符串。"""
    for key in keys:
        raw = record.get(key)
        if raw is None:
            continue
        s = str(raw).strip()
        if s:
            return s
    return ""


def _row_from_post_market_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 getPostMarketList 单条 record 组装插入元组。"""
    accept_id = _first_str(record, ("accept_id", "acceptId", "ACCEPT_ID", "acceptid"))
    acceptid_code = _first_str(
        record,
        ("acceptidCODE", "acceptid_code", "acceptidCode", "ACCEPTIDCODE", "acceptIdCODE"),
    )
    if not acceptid_code:
        return None

    createddate = _first_str(record, ("createddate", "createDate", "createdDate", "createTime"))
    companys = _first_str(record, ("companys", "company", "companysName", "applicant"))
    drgnamecn = _first_str(record, ("drgnamecn", "drugName", "drug_name", "ypmc"))
    drugtype = _first_str(record, ("drugtype", "drugType", "drug_type", "ypzl"))
    registerkind = _first_str(record, ("registerkind", "registerKind", "register_kind", "zcdl"))
    attachment = _first_str(record, ("attachment", "fj", "fileUrl", "file_url", "annex"))

    return (
        accept_id,
        acceptid_code,
        createddate,
        companys,
        drgnamecn,
        drugtype,
        registerkind,
        attachment,
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_market_drug_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入上市后变更列表记录；acceptid_code 已存在则跳过。

    Args:
        db: 数据库客户端。
        records: ``getPostMarketList`` 返回的 ``records`` 列表。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_post_market_record(record, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_market_drug ("
                "accept_id, acceptid_code, createddate, companys, drgnamecn, drugtype, registerkind, attachment, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptid_code) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_market_drug_batch")
    return inserted, skipped

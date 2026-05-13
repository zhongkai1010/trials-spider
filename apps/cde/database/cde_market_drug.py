"""cde_market_drug 表：上市后变更公示按 acceptid_code 唯一 upsert。"""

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
    """从 getPostMarketList 单条 record 组装写入元组。"""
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
    public_notice_date = _first_str(
        record,
        (
            "public_notice_date",
            "publicNoticeDate",
            "noticeDate",
            "notice_date",
            "gsrq",
            "publicdate",
            "publicDate",
        ),
    )
    raw_dl = record.get("is_downloaded")
    if raw_dl is None:
        raw_dl = record.get("isDownloaded")
    is_downloaded = 0
    if raw_dl is not None and str(raw_dl).strip() in ("1", "true", "True", "yes", "Y", "y"):
        is_downloaded = 1

    return (
        accept_id,
        acceptid_code,
        createddate,
        companys,
        drgnamecn,
        drugtype,
        registerkind,
        attachment,
        is_downloaded,
        public_notice_date,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_market_drug_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``acceptid_code`` 批量插入或更新上市后变更列表记录；已下载详情的行不把 ``is_downloaded`` 回写为 0。

    Args:
        db: 数据库客户端。
        records: ``getPostMarketList`` 返回的 ``records`` 列表。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_post_market_record(record, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_market_drug ("
                "accept_id, acceptid_code, createddate, companys, drgnamecn, drugtype, registerkind, attachment, "
                "is_downloaded, public_notice_date, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptid_code) DO UPDATE SET "
                "accept_id = excluded.accept_id, "
                "createddate = excluded.createddate, "
                "companys = excluded.companys, "
                "drgnamecn = excluded.drgnamecn, "
                "drugtype = excluded.drugtype, "
                "registerkind = excluded.registerkind, "
                "attachment = excluded.attachment, "
                "is_downloaded = CASE WHEN cde_market_drug.is_downloaded = 1 THEN 1 ELSE excluded.is_downloaded END, "
                "public_notice_date = excluded.public_notice_date, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_market_drug_batch")
    return written, skipped


def list_cde_market_drug_pending_detail(db: SQLiteClient) -> list[str]:
    """查询 ``is_downloaded = 0`` 且 ``acceptid_code`` 非空的受理编码列表（按 ``id`` 排序）。"""
    rows = db.query(
        "SELECT acceptid_code FROM cde_market_drug "
        "WHERE is_downloaded = 0 AND acceptid_code IS NOT NULL AND trim(acceptid_code) != '' "
        "ORDER BY id"
    )
    out: list[str] = []
    for r in rows:
        raw = r.get("acceptid_code")
        if raw is None:
            continue
        s = str(raw).strip()
        if s:
            out.append(s)
    return out


def update_cde_market_drug_from_detail(
    db: SQLiteClient,
    acceptid_code: str,
    payload: dict[str, Any],
) -> None:
    """用详情页解析结果更新 ``cde_market_drug`` 业务列，并置 ``is_downloaded = 1``。"""

    def _op() -> None:
        db.execute(
            "UPDATE cde_market_drug SET "
            "accept_id = ?, drgnamecn = ?, createddate = ?, companys = ?, "
            "drugtype = ?, registerkind = ?, attachment = ?, public_notice_date = ?, "
            "is_downloaded = 1, updated_at = CURRENT_TIMESTAMP "
            "WHERE acceptid_code = ?",
            (
                str(payload.get("accept_id") or ""),
                str(payload.get("drgnamecn") or ""),
                str(payload.get("createddate") or ""),
                str(payload.get("companys") or ""),
                str(payload.get("drugtype") or ""),
                str(payload.get("registerkind") or ""),
                str(payload.get("attachment") or "[]"),
                str(payload.get("public_notice_date") or ""),
                acceptid_code.strip(),
            ),
        )
        db.commit()

    retry_on_database_lock(_op, "update_cde_market_drug_from_detail")

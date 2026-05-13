"""cde_accept_review 表：审评进度（在审品种）按 acceptid_code 唯一 upsert。"""

from typing import Any, Dict, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _acceptid_code_from_record(record: Dict[str, Any]) -> str | None:
    """从 record 读取 ``acceptidCODE``；空则返回 None。"""
    s = str(record.get("acceptidCODE") or "").strip()
    return s or None


def upsert_cde_accept_review(
    db: SQLiteClient,
    record: Dict[str, Any],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``acceptid_code`` 插入或更新一条在审品种记录。

    Args:
        db: 数据库连接。
        record: API 返回的 record 字典，字段含 acceptid、acceptidCODE、drgnamecn、drugtype、
            applytype、registerkind、companys、createdate。

    Returns:
        ``(written, skipped)``：成功写入（新增或更新）为 ``(1, 0)``；受理号或 acceptid_code 无效为 ``(0, 0)``。
    """
    accept_id = (record.get("acceptid") or "").strip()
    acceptid_code = _acceptid_code_from_record(record)
    if not accept_id or not acceptid_code:
        return 0, 0

    drug_name = (record.get("drgnamecn") or "").strip()
    drug_type = (record.get("drugtype") or "").strip()
    application_type = (record.get("applytype") or "").strip()
    registration_class = (record.get("registerkind") or "").strip()
    company_name = (record.get("companys") or "").strip()
    acceptance_date = (record.get("createdate") or "").strip()

    row = (
        acceptid_code,
        accept_id,
        drug_name,
        drug_type,
        application_type,
        registration_class,
        company_name,
        acceptance_date,
        1 if int(is_sync) == 1 else 0,
    )

    def _op() -> None:
        db.execute(
            "INSERT INTO cde_accept_review ("
            "acceptid_code, accept_id, drug_name, drug_type, application_type, "
            "registration_class, company_name, acceptance_date, is_sync"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(acceptid_code) DO UPDATE SET "
            "accept_id = excluded.accept_id, "
            "drug_name = excluded.drug_name, "
            "drug_type = excluded.drug_type, "
            "application_type = excluded.application_type, "
            "registration_class = excluded.registration_class, "
            "company_name = excluded.company_name, "
            "acceptance_date = excluded.acceptance_date, "
            "is_sync = excluded.is_sync, "
            "updated_at = CURRENT_TIMESTAMP",
            row,
        )
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_accept_review")
    rows = db.cursor.rowcount
    return (1, 0) if rows > 0 else (0, 0)

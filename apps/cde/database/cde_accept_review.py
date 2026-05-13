"""cde_accept_review 表：审评进度（在审品种）数据新增，acceptid_code（API acceptidCODE）相同则跳过。"""

from typing import Any, Dict, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _acceptid_code_from_record(record: Dict[str, Any]) -> str | None:
    """从 record 读取 acceptidCODE（兼容大小写），空则返回 None。"""
    raw = record.get("acceptidCODE")
    if raw is None:
        raw = record.get("acceptidcode")
    s = (raw if raw is not None else "").strip()
    return s or None


def insert_cde_accept_review(
    db: SQLiteClient,
    record: Dict[str, Any],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """插入一条在审品种记录，acceptid_code 已存在则跳过。

    Args:
        db: 数据库连接。
        record: API 返回的 record 字典，字段含 acceptid、acceptidCODE、drgnamecn、drugtype、
            applytype、registerkind、companys、createdate。

    Returns:
        (inserted, skipped): 1,0 表示新增成功，0,1 表示跳过（已存在或无效 record）。
    """
    acceptance_number = (record.get("acceptid") or "").strip()
    acceptid_code = _acceptid_code_from_record(record)
    if not acceptance_number or not acceptid_code:
        return 0, 0

    drug_name = (record.get("drgnamecn") or "").strip()
    drug_type = (record.get("drugtype") or "").strip()
    application_type = (record.get("applytype") or "").strip()
    registration_class = (record.get("registerkind") or "").strip()
    company_name = (record.get("companys") or "").strip()
    acceptance_date = (record.get("createdate") or "").strip()

    row = (
        acceptid_code,
        acceptance_number,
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
            "acceptid_code, acceptance_number, drug_name, drug_type, application_type, "
            "registration_class, company_name, acceptance_date, is_sync"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(acceptid_code) DO NOTHING",
            row,
        )
        db.commit()

    retry_on_database_lock(_op, "insert_cde_accept_review")
    rows = db.cursor.rowcount
    return (1, 0) if rows > 0 else (0, 1)

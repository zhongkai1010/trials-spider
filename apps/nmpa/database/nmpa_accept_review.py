"""nmpa_accept_review 表：审评进度（在审品种）数据新增，acceptance_number 相同则跳过。"""

from typing import Any, Dict, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def insert_nmpa_accept_review(
    db: SQLiteClient,
    record: Dict[str, Any],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """插入一条在审品种记录，acceptance_number 已存在则跳过。

    使用 INSERT ... WHERE NOT EXISTS，不依赖 UNIQUE 约束。

    Args:
        db: 数据库连接
        record: API 返回的 record 字典，字段：acceptid, drgnamecn, drugtype, applytype,
                registerkind, companys, createdate

    Returns:
        (inserted, skipped): 1,0 表示新增成功，0,1 表示跳过（已存在）
    """
    acceptance_number = (record.get("acceptid") or "").strip()
    if not acceptance_number:
        return 0, 0

    drug_name = (record.get("drgnamecn") or "").strip()
    drug_type = (record.get("drugtype") or "").strip()
    application_type = (record.get("applytype") or "").strip()
    registration_class = (record.get("registerkind") or "").strip()
    company_name = (record.get("companys") or "").strip()
    acceptance_date = (record.get("createdate") or "").strip()

    sql = """
    INSERT INTO nmpa_accept_review (
        acceptance_number, drug_name, drug_type, application_type,
        registration_class, company_name, acceptance_date, is_sync
    )
    SELECT ?, ?, ?, ?, ?, ?, ?, ?
    WHERE NOT EXISTS (SELECT 1 FROM nmpa_accept_review WHERE acceptance_number = ?)
    """

    def _op() -> None:
        db.execute(
            sql,
            (
                acceptance_number,
                drug_name,
                drug_type,
                application_type,
                registration_class,
                company_name,
                acceptance_date,
                1 if int(is_sync) == 1 else 0,
                acceptance_number,
            ),
        )
        db.commit()

    retry_on_database_lock(_op, "insert_nmpa_accept_review")
    rows = db.cursor.rowcount
    return (1, 0) if rows > 0 else (0, 1)

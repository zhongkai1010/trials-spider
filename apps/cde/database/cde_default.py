"""cde_default 表：临床试验默示许可列表写入，受理号已存在则跳过。"""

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


def _row_from_clinical_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 getCliniCalList 单条 record 组装插入元组。

    Args:
        record: ``data.records`` 中单条对象。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；受理号为空时返回 ``None``。
    """
    acceptance_number = _first_str(
        record,
        (
            "acceptid",
            "acceptId",
            "ACCEPTID",
            "acceptance_number",
            "acceptanceNumber",
            "slh",
        ),
    )
    if not acceptance_number:
        return None

    drug_name = _first_str(record, ("drgnamecn", "drugName", "drug_name", "ypmc"))
    applicant_name = _first_str(
        record,
        (
            "companys",
            "company",
            "applicantName",
            "applicant_name",
            "sqrmc",
            "applicant",
        ),
    )
    indication = _first_str(record, ("indication", "适应症", "syz"))
    registration_class = _first_str(
        record,
        (
            "registerClass",
            "registerclass",
            "registration_class",
            "registrationClass",
            "regType",
            "regtype",
            "zcdl",
        ),
    )
    nid_code = _first_str(
        record,
        (
            "nid",
            "nidCODE",
            "nid_code",
            "nidCode",
            "NIDCODE",
            "clinicalNid",
            "clinical_nid",
            "third_party_id",
        ),
    )

    return (
        acceptance_number,
        drug_name,
        applicant_name,
        indication,
        registration_class,
        nid_code,
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_default_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入默示许可列表记录；受理号已存在则跳过。

    Args:
        db: 数据库客户端。
        records: ``getCliniCalList`` 返回的 ``records`` 列表。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_clinical_record(record, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_default ("
                "acceptance_number, drug_name, applicant_name, indication, registration_class, nid_code, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptance_number) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_default_batch")
    return inserted, skipped

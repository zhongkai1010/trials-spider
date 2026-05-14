"""附条件批准品种公示: 写入 SQLite 表 ``cde_consultation``, 按 ``(variety_name, indication)`` 唯一 upsert.

勿与 ``database.cde_consultation`` 混淆: 该模块写入沟通交流表 ``cde_communication``.
"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _cell(value: Any) -> str:
    """将接口字段值转为写入库用的字符串；``None`` 或仅空白则为空串。"""
    if value is None:
        return ""
    return str(value).strip()


def _row_from_conditional_list_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...]:
    """将平铺后的 ``getFtjpzqdList`` 单行转为写入 ``cde_consultation`` 的列值元组。

    与站点当前结构一致：父级 ``ypmc``、``ssxkcyr``；子级 ``instruction``、``ftjpzLimit``、
    ``bcftjpzDate``（本次附条件批准时间）、``ypzczsyxq``（注册证书有效期，有则写无则空）、``state``。

    Args:
        record: 父级与 ``list`` 子项已合并的一行字典。
        is_sync: 写入 ``is_sync``；仅 ``1`` 写 1，其余写 0。

    Returns:
        与 ``INSERT INTO cde_consultation (...)`` 列顺序一致的八元组。
    """
    variety_name = _cell(record.get("ypmc"))
    marketing_authorization_holder = _cell(record.get("ssxkcyr"))
    indication = _cell(record.get("instruction"))
    conditional_approval_date = _cell(record.get("bcftjpzDate"))
    conditional_study_years = _cell(record.get("ftjpzLimit"))
    certificate_validity = _cell(record.get("ypzczsyxq"))
    variety_status = _cell(record.get("state"))

    return (
        variety_name,
        marketing_authorization_holder,
        indication,
        conditional_approval_date,
        conditional_study_years,
        certificate_validity,
        variety_status,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_conditional_list_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``(variety_name, indication)`` 批量插入或更新附条件批准品种列表。

    Args:
        db: 数据库客户端。
        records: 接口 ``data.records`` 经平铺后的行列表。
        is_sync: 写入 ``is_sync``，默认 0。

    Returns:
        ``(written, skipped)``。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_conditional_list_record(record, is_sync=is_sync)
            db.execute(
                "INSERT INTO cde_consultation ("
                "variety_name, marketing_authorization_holder, indication, "
                "conditional_approval_date, conditional_study_years, certificate_validity, "
                "variety_status, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(variety_name, indication) DO UPDATE SET "
                "marketing_authorization_holder = excluded.marketing_authorization_holder, "
                "conditional_approval_date = excluded.conditional_approval_date, "
                "conditional_study_years = excluded.conditional_study_years, "
                "certificate_validity = excluded.certificate_validity, "
                "variety_status = excluded.variety_status, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_conditional_list_batch")
    return written, skipped

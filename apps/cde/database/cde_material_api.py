"""cde_material_api 表：原料药登记列表写入，登记号已存在则跳过。"""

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


def _row_from_yfb_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 getYfbListHc 单条 record 组装插入元组。"""
    registration_number = _first_str(
        record,
        (
            "djh",
            "DJH",
            "registerNo",
            "registerNO",
            "registrationNumber",
            "registration_number",
            "yfdjh",
            "yfbh",
            "登记号",
        ),
    )
    if not registration_number:
        return None

    variety_name = _first_str(
        record,
        ("ypmc", "varietyName", "variety_name", "drgnamecn", "productName", "品种名称"),
    )
    company_name = _first_str(
        record,
        ("companys", "companyName", "company_name", "qymc", "enterpriseName"),
    )
    company_address = _first_str(
        record,
        ("address", "companyAddress", "company_address", "qydz", "dz"),
    )
    product_source = _first_str(
        record,
        ("productSource", "product_source", "cply", "source", "来源"),
    )
    package_spec = _first_str(
        record,
        ("packageSpec", "package_spec", "bzgg", "packSpec"),
    )
    specification = _first_str(
        record,
        ("specification", "spec", "gg", "strength", "规格"),
    )
    update_date = _first_str(
        record,
        ("updatedate", "updateDate", "update_date", "gxsj", "modifyDate"),
    )
    co_review_with_preparation_result = _first_str(
        record,
        (
            "coReviewResult",
            "co_review_result",
            "yzztgsspjg",
            "commonReview",
            "与制剂共同审评审批结果",
        ),
    )
    validity_period = _first_str(
        record,
        ("validityPeriod", "validity_period", "yxq", "validDate", "有效期"),
    )
    remarks = _first_str(record, ("remarks", "remark", "bz", "memo", "备注"))

    return (
        registration_number,
        variety_name,
        company_name,
        company_address,
        product_source,
        package_spec,
        specification,
        update_date,
        co_review_with_preparation_result,
        validity_period,
        remarks,
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_material_api_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入原料药登记列表记录；登记号已存在则跳过。

    Args:
        db: 数据库客户端。
        records: ``getYfbListHc`` 返回的 ``records`` 列表。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_yfb_record(record, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_material_api ("
                "registration_number, variety_name, company_name, company_address, product_source, "
                "package_spec, specification, update_date, co_review_with_preparation_result, "
                "validity_period, remarks, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(registration_number) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_material_api_batch")
    return inserted, skipped

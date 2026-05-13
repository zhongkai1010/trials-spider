"""cde_material_api 表：原料药登记列表写入，登记号已存在则跳过。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _yfb_str(record: Dict[str, Any], key: str) -> str:
    """取 ``record[key]`` 去空白；缺失则返回空字符串。"""
    raw = record.get(key)
    if raw is None:
        return ""
    return str(raw).strip()


def _row_from_yfb_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 ``getYfbListHc`` 的 ``data.records`` 单条组装插入元组。

    仅映射接口字段：``djh`` 登记号、``drgnamecn`` 品种名称、``company`` 企业名称、``regaddress`` 企业地址、
    ``source`` 产品来源、``packageform`` 包装规格、``updatedate`` 更新日期、``glypzjspqk`` 与制剂共同审评审批结果。
    ``specification``、``validity_period``、``remarks`` 本接口无对应字段，固定写空串。
    """
    registration_number = _yfb_str(record, "djh")
    if not registration_number:
        return None

    variety_name = _yfb_str(record, "drgnamecn")
    company_name = _yfb_str(record, "company")
    company_address = _yfb_str(record, "regaddress")
    product_source = _yfb_str(record, "source")
    package_spec = _yfb_str(record, "packageform")
    specification = _yfb_str(record, "specification")
    update_date = _yfb_str(record, "updatedate")
    co_review_with_preparation_result = _yfb_str(record, "glypzjspqk")
    validity_period = _yfb_str(record, "wjYxq")  
    remarks = _yfb_str(record, "memo")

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

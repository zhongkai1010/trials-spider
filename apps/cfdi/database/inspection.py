"""cfdi_inspections 表：数据库操作函数。

用于存储监督检查信息的明细数据。
"""

import json
import sqlite3
from typing import Dict, List, Optional, Tuple

from common.sqlite import SQLiteClient


def insert_or_update_inspections(
    db: SQLiteClient, registration_number: str, institution_name: str, inspections_data: List[Dict[str, str]]
) -> int:
    """插入或更新监督检查明细数据

    如果记录已存在（根据 registration_number, inspection_date, inspection_category），则更新；
    否则插入新记录。

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        institution_name: 机构名称
        inspections_data: 监督检查数据列表，每个元素包含：
            - inspection_date: 检查日期
            - inspection_category: 检查类别
            - inspection_result: 监督检查结果
            - handling_status: 处理情况

    Returns:
        int: 插入/更新的记录数

    Raises:
        sqlite3.Error: 如果数据库操作失败
    """
    if not inspections_data:
        return 0

    insert_count = 0
    update_count = 0

    # 使用事务批量处理
    db.conn.execute("BEGIN TRANSACTION")

    try:
        for item in inspections_data:
            inspection_date = item.get("检查日期", "").strip()
            inspection_category = item.get("检查类别", "").strip()
            inspection_result = item.get("监督检查结果", "").strip()
            handling_status = item.get("处理情况", "").strip()

            if not inspection_date:
                continue

            # 检查记录是否已存在
            check_sql = """
            SELECT id FROM cfdi_inspections
            WHERE registration_number = ? AND inspection_date = ? AND inspection_category = ?
            LIMIT 1
            """
            result = db.execute(
                check_sql, (registration_number, inspection_date, inspection_category)
            )
            existing = result.fetchone()

            if existing:
                # 更新记录
                update_sql = """
                UPDATE cfdi_inspections
                SET institution_name = ?,
                    inspection_result = ?,
                    handling_status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE registration_number = ? AND inspection_date = ? AND inspection_category = ?
                """
                db.execute(
                    update_sql,
                    (
                        institution_name,
                        inspection_result,
                        handling_status,
                        registration_number,
                        inspection_date,
                        inspection_category,
                    ),
                )
                update_count += 1
            else:
                # 插入新记录
                insert_sql = """
                INSERT INTO cfdi_inspections (
                    registration_number,
                    institution_name,
                    inspection_date,
                    inspection_category,
                    inspection_result,
                    handling_status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """
                db.execute(
                    insert_sql,
                    (
                        registration_number,
                        institution_name,
                        inspection_date,
                        inspection_category,
                        inspection_result,
                        handling_status,
                    ),
                )
                insert_count += 1

        db.conn.commit()
    except Exception as e:
        db.conn.rollback()
        raise sqlite3.Error(f"插入或更新监督检查数据失败: {e}") from e

    return insert_count + update_count


def sync_inspections_from_json(
    db: SQLiteClient, registration_number: str, institution_name: str, json_data: Optional[str]
) -> int:
    """从 JSON 字符串同步监督检查数据到明细表

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        institution_name: 机构名称
        json_data: JSON 字符串，包含监督检查数据列表

    Returns:
        int: 同步的记录数
    """
    if not json_data or json_data.strip() == "":
        # 如果 JSON 为空，删除该备案号的所有监督检查记录
        delete_sql = "DELETE FROM cfdi_inspections WHERE registration_number = ?"
        db.execute_and_commit(delete_sql, (registration_number,))
        return 0

    try:
        inspections_list = json.loads(json_data)
        if not isinstance(inspections_list, list):
            return 0
        return insert_or_update_inspections(db, registration_number, institution_name, inspections_list)
    except (json.JSONDecodeError, ValueError) as e:
        raise ValueError(f"解析监督检查 JSON 数据失败: {e}") from e


def get_all_institutions_with_inspections(db: SQLiteClient) -> List[Tuple[str, str, str]]:
    """查询所有有监督检查数据的机构记录

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Tuple[str, str, str]]: 返回 (registration_number, institution_name, supervision_inspection_info) 元组列表
    """
    query_sql = """
    SELECT registration_number, institution_name, supervision_inspection_info
    FROM cfdi_institutions
    WHERE supervision_inspection_info IS NOT NULL
      AND supervision_inspection_info != ''
    """
    result = db.execute(query_sql)
    return result.fetchall()

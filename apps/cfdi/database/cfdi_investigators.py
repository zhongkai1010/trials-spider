"""cfdi_investigators 表：数据库操作函数。

用于存储注册专业和主要研究者的明细数据。
"""

import json
import sqlite3
from typing import Dict, List, Optional, Tuple

from common.database import SQLiteClient


def insert_or_update_investigators(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    investigators_data: List[Dict[str, str]],
    *,
    is_sync: int = 0,
) -> int:
    """插入或更新研究者明细数据

    使用 INSERT ... ON CONFLICT(...) DO UPDATE SET 实现：若 (registration_number, specialty_name, principal_investigator) 已存在则更新，否则插入。

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        institution_name: 机构名称
        investigators_data: 研究者数据列表，每个元素包含：
            - specialty_name: 专业名称
            - principal_investigator: 主要研究者
            - title: 职称
            - registration_time: 专业备案时间

    Returns:
        int: 插入/更新的记录数

    Raises:
        sqlite3.Error: 如果数据库操作失败
    """
    if not investigators_data:
        return 0

    upsert_sql = """
    INSERT INTO cfdi_investigators (
        registration_number,
        institution_name,
        specialty_name,
        principal_investigator,
        title,
        registration_time
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(registration_number, specialty_name, principal_investigator) DO UPDATE SET
        institution_name = excluded.institution_name,
        title = excluded.title,
        registration_time = excluded.registration_time,
        is_sync = excluded.is_sync,
        updated_at = CURRENT_TIMESTAMP
    """
    count = 0

    db.execute("BEGIN TRANSACTION")
    try:
        for item in investigators_data:
            specialty_name = item.get("专业名称", "").strip()
            principal_investigator = item.get("主要研究者", "").strip()
            title = item.get("职称", "").strip()
            registration_time = item.get("专业备案时间", "").strip()

            if not specialty_name or not principal_investigator:
                continue

            db.execute(
                upsert_sql,
                (
                    registration_number,
                    institution_name,
                    specialty_name,
                    principal_investigator,
                    title,
                    registration_time,
                    1 if int(is_sync) == 1 else 0,
                ),
            )
            count += 1

        db.commit()
    except Exception as e:
        db.rollback()
        raise sqlite3.Error(f"插入或更新研究者数据失败: {e}") from e

    return count


def sync_investigators_from_json(
    db: SQLiteClient, registration_number: str, institution_name: str, json_data: Optional[str]
) -> int:
    """从 JSON 字符串同步研究者数据到明细表

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        institution_name: 机构名称
        json_data: JSON 字符串，包含研究者数据列表

    Returns:
        int: 同步的记录数
    """
    if not json_data or json_data.strip() == "":
        # JSON 为空时不删除已有数据，直接返回 0
        return 0

    try:
        investigators_list = json.loads(json_data)
        if not isinstance(investigators_list, list):
            return 0
        return insert_or_update_investigators(db, registration_number, institution_name, investigators_list)
    except (json.JSONDecodeError, ValueError) as e:
        raise ValueError(f"解析研究者 JSON 数据失败: {e}") from e


def get_all_institutions_with_investigators(db: SQLiteClient) -> List[Tuple[str, str, str]]:
    """查询所有有研究者数据的机构记录（is_parsed = 1）

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Tuple[str, str, str]]: 返回 (registration_number, institution_name, registered_specialty_and_principal_investigator) 元组列表
    """
    query_sql = """
    SELECT registration_number, institution_name, registered_specialty_and_principal_investigator
    FROM cfdi_institutions
    WHERE registered_specialty_and_principal_investigator IS NOT NULL
      AND registered_specialty_and_principal_investigator != ''
      AND is_parsed = 1
    """
    result = db.execute(query_sql)
    return result.fetchall()

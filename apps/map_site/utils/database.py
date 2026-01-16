"""
数据库操作模块（SOP 站点名称映射版）

提供站点名称映射相关的数据库操作功能。
"""

from typing import Any, Dict, List, Optional

from common.sqlite import SQLiteClient


def fetch_cfdi_institution_names(db: SQLiteClient) -> List[Dict[str, str]]:
    """从 cfdi_institutions 表中提取机构名称

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id, country, province, city, district
    """
    query_sql = """
        SELECT registration_number, institution_name, province, city, district
        FROM cfdi_institutions
        WHERE institution_name IS NOT NULL
          AND institution_name != ''
    """
    rows = db.query(query_sql)
    result = []
    for row in rows:
        name = row["institution_name"]
        registration_number = row["registration_number"] or ""
        if name:
            result.append(
                {
                    "name": name,
                    "source": "cfdi_institutions",
                    "third_party_id": registration_number,
                    "country": "中国",
                    "province": row.get("province") or None,
                    "city": row.get("city") or None,
                    "district": row.get("district") or None,
                }
            )
    return result


def count_ctr_trials_rows_to_process(db: SQLiteClient) -> int:
    """统计 ctr_trials_details 中需要处理的记录数

    Returns:
        int: 满足条件的行数
    """
    count_sql = """
        SELECT COUNT(*) as count
        FROM ctr_trials_details
        WHERE (recruitment_locations IS NOT NULL AND recruitment_locations != '')
           OR (secondary_sponsor IS NOT NULL AND secondary_sponsor != '')
    """
    rows = db.query(count_sql)
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_ctr_trials_rows_by_range(
    db: SQLiteClient, start_index: int, end_index: int
) -> List[Dict[str, Any]]:
    """按区间拉取 ctr_trials_details 记录（用于线程/进程分段处理）

    说明：
    - 只返回需要解析的字段，减少 IO
    - 使用 LIMIT/OFFSET 以支持按范围读取

    Args:
        db: SQLite 客户端对象
        start_index: 起始偏移（0-based）
        end_index: 结束偏移（包含）

    Returns:
        List[Dict[str, Any]]: 行数据列表
    """
    if end_index < start_index:
        return []

    count = end_index - start_index + 1
    query_sql = """
        SELECT registration_number, recruitment_locations, secondary_sponsor
        FROM ctr_trials_details
        WHERE (recruitment_locations IS NOT NULL AND recruitment_locations != '')
           OR (secondary_sponsor IS NOT NULL AND secondary_sponsor != '')
        LIMIT ? OFFSET ?
    """
    return db.query(query_sql, (count, start_index))


def fetch_cde_trials_rows_by_range(
    db: SQLiteClient, start_index: int, end_index: int
) -> List[Dict[str, Any]]:
    """按区间拉取 cde_trials 记录（用于线程/进程分段处理）

    说明：
    - 只返回需要解析的字段，减少 IO
    - 使用 LIMIT/OFFSET 以支持按范围读取

    Args:
        db: SQLite 客户端对象
        start_index: 起始偏移（0-based）
        end_index: 结束偏移（包含）

    Returns:
        List[Dict[str, Any]]: 行数据列表
    """
    if end_index < start_index:
        return []

    count = end_index - start_index + 1
    query_sql = """
        SELECT registration_number, principal_investigator_info, participating_institutions_info
        FROM cde_trials
        WHERE (principal_investigator_info IS NOT NULL AND principal_investigator_info != '')
           OR (participating_institutions_info IS NOT NULL AND participating_institutions_info != '')
        LIMIT ? OFFSET ?
    """
    return db.query(query_sql, (count, start_index))


def count_cde_trials_rows_to_process(db: SQLiteClient) -> int:
    """统计 cde_trials 中需要处理的记录数

    Returns:
        int: 满足条件的行数
    """
    count_sql = """
        SELECT COUNT(*) as count
        FROM cde_trials
        WHERE (principal_investigator_info IS NOT NULL AND principal_investigator_info != '')
           OR (participating_institutions_info IS NOT NULL AND participating_institutions_info != '')
    """
    rows = db.query(count_sql)
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def check_name_exists(
    db: SQLiteClient,
    name: str,
    third_party_id: str,
    source: str,
) -> bool:
    """检查 map_site_names 表中是否存在指定的记录

    Args:
        db: SQLite 客户端对象
        name: 原始名称
        third_party_id: 第三方ID
        source: 数据来源

    Returns:
        bool: 如果记录存在返回 True，否则返回 False
    """
    check_sql = """
        SELECT COUNT(*) as count
        FROM map_site_names
        WHERE name = ? AND third_party_id = ? AND source = ?
    """
    try:
        rows = db.query(check_sql, (name, third_party_id, source))
        if rows and rows[0].get("count", 0) > 0:
            return True
        return False
    except Exception:
        return False


def insert_name_to_table(
    db: SQLiteClient,
    original_name: str,
    clean_name: str,
    source: str,
    third_party_id: str,
    category: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
) -> bool:
    """插入名称到 map_site_names 表

    注意：调用此函数前应确保记录不存在，函数内部不再进行重复检查。

    Args:
        db: SQLite 客户端对象
        original_name: 原始名称（写入name字段）
        clean_name: 规范化后的名称（写入clean_name字段）
        source: 数据来源
        third_party_id: 第三方ID
        category: 分类
        country: 国家
        province: 省
        city: 市
        district: 区
        address: 原始地址文本

    Returns:
        bool: 是否成功插入
    """
    insert_sql = """
        INSERT INTO map_site_names (name, clean_name, source, third_party_id, category, country, province, city, district, address)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    try:
        db.execute_and_commit(
            insert_sql,
            (
                original_name,
                clean_name,
                source,
                third_party_id,
                category,
                country,
                province,
                city,
                district,
                address,
            ),
        )
        return True
    except Exception:
        return False


def count_map_site_names_cn_pure_rows_to_process(db: SQLiteClient) -> int:
    """统计 map_site_names 中 category=cn_pure 且 clean_name 非空的记录数"""
    count_sql = """
        SELECT COUNT(*) as count
        FROM map_site_names
        WHERE category = 'cn_pure'
          AND clean_name IS NOT NULL
          AND clean_name != ''
    """
    rows = db.query(count_sql)
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_map_site_names_cn_pure_rows_by_range(
    db: SQLiteClient, start_index: int, end_index: int
) -> List[Dict[str, Any]]:
    """按区间拉取 map_site_names 中 category=cn_pure 的记录（用于进程分段处理）"""
    if end_index < start_index:
        return []

    count = end_index - start_index + 1
    query_sql = """
        SELECT id, clean_name, address, province, city, district
        FROM map_site_names
        WHERE category = 'cn_pure'
          AND clean_name IS NOT NULL
          AND clean_name != ''
        LIMIT ? OFFSET ?
    """
    return db.query(query_sql, (count, start_index))


def update_map_site_names_clean_name_and_location(
    db: SQLiteClient,
    record_id: int,
    clean_name: str,
    province: Optional[str],
    city: Optional[str],
    district: Optional[str],
) -> None:
    """更新 map_site_names 的 clean_name / province / city / district 字段"""
    update_sql = """
        UPDATE map_site_names
        SET clean_name = ?,
            province = ?,
            city = ?,
            district = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """
    db.execute_and_commit(update_sql, (clean_name, province, city, district, record_id))

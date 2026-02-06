"""ctr_trials_institutions 表 CRUD，供 institution worker 使用。"""

from common.database import SQLiteClient


def ctr_trials_institution_exists(
    db: SQLiteClient, registration_number: str, institution_name: str
) -> bool:
    """检查 (registration_number, institution_name) 是否已存在，用于去重。"""
    cursor = db.execute(
        "SELECT 1 FROM ctr_trials_institutions WHERE registration_number = ? AND institution_name = ? LIMIT 1",
        (registration_number, institution_name),
    )
    return cursor.fetchone() is not None


def insert_ctr_trial_institution(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    organization_level: str = "",
    country: str = "",
    province: str = "",
    city: str = "",
    district: str = "",
    address: str = "",
    is_lead_unit: int = 0,
) -> bool:
    """向 ctr_trials_institutions 插入一条记录。

    先检查 (registration_number, institution_name) 是否已存在，已存在则返回 False 不插入；
    不存在则插入并返回 True。依赖表唯一约束/索引 idx_ctr_trials_institutions_unique 防止重复。
    """
    if not registration_number or not institution_name:
        return False
    if ctr_trials_institution_exists(db, registration_number, institution_name):
        return False
    sql = """
    INSERT INTO ctr_trials_institutions (
        registration_number, institution_name, organization_level,
        country, province, city, district, address, is_lead_unit
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    cursor = db.execute(
        sql,
        (
            registration_number,
            institution_name,
            organization_level or "",
            country or "",
            province or "",
            city or "",
            district or "",
            address or "",
            is_lead_unit,
        ),
    )
    db.commit()
    return cursor.rowcount > 0

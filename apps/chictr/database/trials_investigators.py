"""ctr_trials_investigators 表 CRUD，供 investigator worker 使用。"""

from common.database import SQLiteClient


def insert_ctr_trial_investigator(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    investigator_name: str,
    phone: str = "",
    fax: str = "",
    email: str = "",
    country: str = "",
    province: str = "",
    city: str = "",
    district: str = "",
    address: str = "",
) -> bool:
    """向 ctr_trials_investigators 插入一条记录。

    同 (registration_number, institution_name, investigator_name) 已存在则忽略，返回 False；否则插入返回 True。
    """
    sql = """
    INSERT OR IGNORE INTO ctr_trials_investigators (
        registration_number, institution_name, investigator_name,
        phone, fax, email, country, province, city, district, address
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    cursor = db.execute(
        sql,
        (
            registration_number or "",
            institution_name or "",
            investigator_name or "",
            phone or "",
            fax or "",
            email or "",
            country or "",
            province or "",
            city or "",
            district or "",
            address or "",
        ),
    )
    db.commit()
    return cursor.rowcount > 0

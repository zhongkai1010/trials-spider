"""trials_institution_names 表：查询、统计与 upsert。"""

from typing import Optional

from common.database import SQLiteClient


def upsert_trials_institution_name(
    db: SQLiteClient,
    name: str,
    source: str,
    third_party_id: str,
    clean_name: Optional[str] = None,
    category: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_manual: int = 0,
) -> bool:
    """按 (name, third_party_id, source) upsert 到 trials_institution_names 表。

    有则更新（有值优先），无则新增。
    当已有记录 is_manual=1 时，country/province/city/district/address 不会被覆盖。

    Args:
        db: SQLite 客户端对象
        name: 机构名称（必填）
        source: 来源（如 cde_trials）
        third_party_id: 第三方 ID（如 registration_number）
        clean_name: 清洗后的名称
        category: 分类
        country: 国家
        province: 省份
        city: 城市
        district: 区县
        address: 地址
        is_manual: 是否手动维护（0=否，1=是）

    Returns:
        bool: 操作是否成功
    """
    n = (name or "").strip()
    if not n:
        return False

    db.execute_and_commit(
        """
        INSERT INTO trials_institution_names (
            name, clean_name, category,
            country, province, city, district, address,
            source, third_party_id, is_manual
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name, third_party_id, source) DO UPDATE SET
            category = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.category, '')), ''),
                category
            ),
            country = CASE
                WHEN is_manual = 1 THEN country
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.country, '')), ''),
                    country
                )
            END,
            province = CASE
                WHEN is_manual = 1 THEN province
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.province, '')), ''),
                    province
                )
            END,
            city = CASE
                WHEN is_manual = 1 THEN city
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.city, '')), ''),
                    city
                )
            END,
            district = CASE
                WHEN is_manual = 1 THEN district
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.district, '')), ''),
                    district
                )
            END,
            address = CASE
                WHEN is_manual = 1 THEN address
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.address, '')), ''),
                    address
                )
            END,
            is_manual = CASE
                WHEN is_manual = 1 OR excluded.is_manual = 1 THEN 1
                ELSE 0
            END,
            updated_at = CURRENT_TIMESTAMP
        """,
        (n, clean_name, category, country, province, city, district, address, source, third_party_id, is_manual),
    )
    return True

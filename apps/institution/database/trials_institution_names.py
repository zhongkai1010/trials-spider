"""trials_institution_names 表：查询、统计与 upsert。

根据 category 自动路由到对应的拆分表：
  - cn_pure       -> trials_institution_cn_pure_names
  - cn_eng_mixed  -> trials_institution_cn_eng_mixed_names
  - eng_pure      -> trials_institution_eng_pure_names
  - none_lang     -> trials_institution_none_lang_names
拆分表不含 category 字段。
"""

from typing import Optional

from common.database import SQLiteClient

# category -> 拆分表名 映射
_CATEGORY_TABLE_MAP = {
    "cn_pure": "trials_institution_cn_pure_names",
    "cn_eng_mixed": "trials_institution_cn_eng_mixed_names",
    "eng_pure": "trials_institution_eng_pure_names",
    "none_lang": "trials_institution_none_lang_names",
}


def _get_table_name(category: str) -> str:
    """根据 category 返回对应的拆分表名。

    Args:
        category: 分类名称（cn_pure / cn_eng_mixed / eng_pure / none_lang）

    Returns:
        str: 对应的表名

    Raises:
        ValueError: category 不在已知映射中
    """
    table = _CATEGORY_TABLE_MAP.get(category)
    if not table:
        raise ValueError(f"未知的 category: {category!r}，可选值: {', '.join(_CATEGORY_TABLE_MAP.keys())}")
    return table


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
    """按 (name, third_party_id, source) upsert 到对应 category 拆分表。

    有则更新（有值优先），无则新增。

    Args:
        db: SQLite 客户端对象
        name: 机构名称（必填）
        source: 来源（如 cde_trials）
        third_party_id: 第三方 ID（如 registration_number）
        clean_name: 清洗后的名称
        category: 分类（必填，用于确定写入哪张拆分表）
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
    if not category:
        return False

    table = _get_table_name(category)
    db.execute_and_commit(
        f"""
        INSERT INTO {table} (
            name, clean_name,
            country, province, city, district, address,
            source, third_party_id, is_manual
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name, third_party_id, source) DO UPDATE SET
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
        (n, clean_name, country, province, city, district, address, source, third_party_id, is_manual),
    )
    return True

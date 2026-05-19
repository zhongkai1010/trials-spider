"""cde_trials_drug 表：按业务唯一键 upsert 试验药明细。"""

from typing import Optional

from common.database import SQLiteClient


def upsert_cde_trials_drug(
    db: SQLiteClient,
    registration_number: str,
    drug_name: Optional[str],
    drug_type: Optional[str],
    indication: Optional[str],
    generic_name_cn: str,
    generic_name_en: str,
    product_name: str,
    dosage_form: str,
    specification: str,
    dosage_usage: str,
    treatment_duration: str,
    *,
    commit: bool = True,
) -> None:
    """按 ``UNIQUE(registration_number, drug_name, generic_name_cn, product_name, dosage_form, specification)`` upsert。

    与 ``test_drug`` JSON 展开行一一对应；``commit=False`` 时由调用方批量 ``commit``。

    Args:
        db: SQLite 客户端。
        registration_number: 登记号。
        drug_name: 主表药物名称。
        drug_type: 主表药物类型。
        indication: 主表适应症。
        generic_name_cn: 自 ``name`` 解析的中文通用名。
        generic_name_en: 自 ``name`` 解析的英文通用名。
        product_name: 自 ``name`` 解析的商品名称。
        dosage_form: 自 ``usage`` 解析的剂型。
        specification: 自 ``usage`` 解析的规格。
        dosage_usage: 自 ``usage`` 解析的用法用量。
        treatment_duration: 自 ``usage`` 解析的用药时程。
        commit: 是否在语句后提交。
    """
    rn = (registration_number or "").strip()
    if not rn:
        return

    def _s(v: Optional[str]) -> str:
        return (v if v is not None else "").strip()

    sql = """
        INSERT INTO cde_trials_drug (
            registration_number,
            drug_name,
            drug_type,
            indication,
            generic_name_cn,
            generic_name_en,
            product_name,
            dosage_form,
            specification,
            dosage_usage,
            treatment_duration
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(registration_number, drug_name, generic_name_cn, product_name, dosage_form, specification)
        DO UPDATE SET
            drug_type = excluded.drug_type,
            indication = excluded.indication,
            generic_name_en = excluded.generic_name_en,
            dosage_usage = excluded.dosage_usage,
            treatment_duration = excluded.treatment_duration,
            updated_at = CURRENT_TIMESTAMP
        """
    params = (
        rn,
        _s(drug_name),
        _s(drug_type),
        _s(indication),
        _s(generic_name_cn),
        _s(generic_name_en),
        _s(product_name),
        _s(dosage_form),
        _s(specification),
        _s(dosage_usage),
        _s(treatment_duration),
    )
    if commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)

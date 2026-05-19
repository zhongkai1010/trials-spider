"""cde_trials_ethics 表：按 (registration_number, name) upsert 伦理委员会审查明细。"""

from typing import Optional

from common.database import SQLiteClient


def upsert_cde_trials_ethics(
    db: SQLiteClient,
    registration_number: str,
    name: str,
    review_conclusion: Optional[str] = None,
    approval_date: Optional[str] = None,
    *,
    commit: bool = True,
) -> None:
    """按 ``UNIQUE(registration_number, name)`` upsert 一条伦理委员会记录。

    同一登记号下伦理委员会名称重复时，后写入的审查结论与批准日期会覆盖已有行（与表唯一约束一致）。

    Args:
        db: SQLite 客户端。
        registration_number: 登记号。
        name: 伦理委员会名称。
        review_conclusion: 审查结论。
        approval_date: 批准日期。
        commit: 是否在语句后提交。
    """
    rn = (registration_number or "").strip()
    nm = (name or "").strip()
    if not rn or not nm:
        return

    def _s(v: Optional[str]) -> str:
        return (v if v is not None else "").strip()

    sql = """
        INSERT INTO cde_trials_ethics (
            registration_number,
            name,
            review_conclusion,
            approval_date
        ) VALUES (?, ?, ?, ?)
        ON CONFLICT(registration_number, name) DO UPDATE SET
            review_conclusion = excluded.review_conclusion,
            approval_date = excluded.approval_date,
            updated_at = CURRENT_TIMESTAMP
        """
    params = (
        rn,
        nm,
        _s(review_conclusion) or None,
        _s(approval_date) or None,
    )
    if commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)

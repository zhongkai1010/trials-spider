"""cde_trial_ethic -- Repository

伦理委员会审查明细按 (registration_number, name) 唯一 upsert

迁移自 ``apps/cde_trial/database/cde_trial_ethic.py``

"""

from typing import Any, Optional

from sqlalchemy import func

from database.models import CDETrialEthic
from database.repositories.base import BaseRepository


class CDETrialEthicRepository(BaseRepository[CDETrialEthic]):
    model = CDETrialEthic

    def list_by_registration_number(self, reg: str) -> list[CDETrialEthic]:

        return self.list_by(registration_number=reg, limit=-1)

    def min_approval_date_by_registration_number(self, reg: str) -> Optional[str]:
        """取指定登记号最早的伦理批准日期."""
        rn = (reg or "").strip()
        if not rn:
            return None
        m = self.model
        return self.session.query(func.min(m.approval_date)).filter(m.registration_number == rn).scalar()

    def min_approval_date_by_registration_numbers(self, regs: list[str]) -> dict[str, str | None]:
        """批量取多个登记号最早的伦理批准日期。"""
        registration_numbers = [reg.strip() for reg in regs if (reg or "").strip()]
        if not registration_numbers:
            return {}
        m = self.model
        rows = (
            self.session.query(m.registration_number, func.min(m.approval_date))
            .filter(m.registration_number.in_(registration_numbers))
            .group_by(m.registration_number)
            .all()
        )
        return {str(reg): approval_date for reg, approval_date in rows}

    def fetch_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """按 ``[offset, offset+limit)`` 区间分页查询。

        Args:
            offset: 起始偏移量
            limit: 查询条数

        Returns:
            每行为含 registration_number / name / approval_date / review_conclusion 的 dict。
        """
        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "registration_number": r.registration_number,
                "name": r.name,
                "approval_date": r.approval_date,
                "review_conclusion": r.review_conclusion,
            }
            for r in rows
        ]

    def upsert(
        self,
        registration_number: str,
        name: str,
        review_conclusion: Optional[str] = None,
        approval_date: Optional[str] = None,
        *,
        commit: bool = True,
    ) -> None:
        rn = (registration_number or "").strip()
        nm = (name or "").strip()
        if not rn or not nm:
            return

        def _s(v: Optional[str]) -> str:
            return (v if v is not None else "").strip()

        data = dict(
            registration_number=rn,
            name=nm,
            review_conclusion=_s(review_conclusion) or None,
            approval_date=_s(approval_date) or None,
        )
        self.batch_upsert([data], unique_keys=["registration_number", "name"], commit=commit)

"""cde_trials -- Repository"""

from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy import select, update

from databse.models import CDETrial
from databse.repositories.base import BaseRepository


class CDETrialsRepository(BaseRepository[CDETrial]):
    model = CDETrial

    def count_parsed(self) -> int:
        return self.count(is_parsed=1)

    def count_unconfirmed(self) -> int:
        return self.count(delete_status=0)

    def fetch_all_registration_numbers(self) -> List[str]:
        stmt = select(self.model.registration_number).distinct()

        rows = self.session.execute(stmt).scalars().all()

        return [r for r in rows if r and r.strip()]

    def fetch_registration_numbers_unconfirmed(self) -> List[str]:
        stmt = (
            select(self.model.registration_number)
            .where(self.model.delete_status == 0)
            .order_by(self.model.registration_number)
        )

        rows = self.session.execute(stmt).scalars().all()

        return [r for r in rows if r and r.strip()]

    def get_by_registration_number(self, reg: str) -> Optional[CDETrial]:
        return self.get_or_none(registration_number=reg)

    def update_delete_status(self, reg: str, status: int) -> None:
        rn = (reg or "").strip()

        if not rn:
            return

        stmt = update(self.model).where(self.model.registration_number == rn).values(delete_status=status)

        self.session.execute(stmt)
        self.session.commit()

    def update_delete_status_batch(self, updates: List[Tuple[str, int]]) -> None:
        if not updates:
            return

        for rn, status in updates:
            rn = (rn or "").strip()

            if rn:
                self.session.execute(
                    update(self.model).where(self.model.registration_number == rn).values(delete_status=status)
                )

        self.session.commit()

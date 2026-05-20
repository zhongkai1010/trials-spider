"""cfdi_institutions -- Repository"""

from typing import List, Optional

from sqlalchemy import select, update

from databse.models import CFDIInstitution
from databse.repositories.base import BaseRepository


class CFDIInstitutionsRepository(BaseRepository[CFDIInstitution]):
    model = CFDIInstitution

    def get_by_registration_number(self, reg: str) -> Optional[CFDIInstitution]:
        return self.get_or_none(registration_number=reg)

    def get_all_registration_numbers(self) -> List[str]:
        stmt = select(self.model.registration_number)

        rows = self.session.execute(stmt).scalars().all()

        return [r for r in rows if r and r.strip()]

    def get_undownloaded_count(self) -> int:
        return self.count(is_download=0)

    def mark_deleted_by_registration_numbers(self, regs: List[str]) -> int:
        if not regs:
            return 0

        result = self.session.execute(
            update(self.model).where(self.model.registration_number.in_(regs)).values(is_deleted=1)
        )

        self.session.commit()

        return result.rowcount

    def update_download_status(self, reg: str, is_download: int = 1) -> None:
        self.session.execute(
            update(self.model).where(self.model.registration_number == reg).values(is_download=is_download)
        )

        self.session.commit()

    def reset_all_download_status(self, is_download: int = 0) -> int:
        result = self.session.execute(update(self.model).values(is_download=is_download))

        self.session.commit()

        return result.rowcount

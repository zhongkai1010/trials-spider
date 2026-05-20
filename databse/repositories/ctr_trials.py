"""ctr_trials -- Repository"""

from typing import List, Optional

from sqlalchemy import update

from databse.models import CTRTrial
from databse.repositories.base import BaseRepository


class CTRTrialsRepository(BaseRepository[CTRTrial]):
    model = CTRTrial

    def get_by_registration_number(self, reg: str) -> Optional[CTRTrial]:
        return self.get_or_none(registration_number=reg)

    def count_is_update_zero(self) -> int:
        return self.count(is_update=0)

    def count_delete_status_zero(self) -> int:
        return self.count(delete_status=0)

    def get_undownloaded(self, limit: int = 100) -> List[CTRTrial]:
        return self.list_by(is_download=0, limit=limit)

    def get_unupdated(self, limit: int = 100) -> List[CTRTrial]:
        return self.list_by(is_update=0, limit=limit)

    def get_unchecked_delete_status(self, limit: int = 100) -> List[CTRTrial]:
        return self.list_by(delete_status=0, limit=limit)

    def set_is_update(self, row_id: int, is_update: int = 1) -> int:
        result = self.session.execute(update(self.model).where(self.model.id == row_id).values(is_update=is_update))

        self.session.commit()

        return result.rowcount

    def batch_set_is_update(self, ids: List[int], is_update: int = 1) -> int:
        if not ids:
            return 0

        result = self.session.execute(update(self.model).where(self.model.id.in_(ids)).values(is_update=is_update))

        self.session.commit()

        return result.rowcount

    def batch_update_is_download_by_trial_id(self, trial_ids: List[str], is_download: int = 1) -> int:
        if not trial_ids:
            return 0

        result = self.session.execute(
            update(self.model).where(self.model.trial_id.in_(trial_ids)).values(is_download=is_download)
        )

        self.session.commit()

        return result.rowcount

    def set_delete_status(self, row_id: int, delete_status: int) -> int:
        result = self.session.execute(
            update(self.model).where(self.model.id == row_id).values(delete_status=delete_status)
        )

        self.session.commit()

        return result.rowcount

    def reset_all_is_update_to_zero(self) -> int:
        result = self.session.execute(update(self.model).values(is_update=0))

        self.session.commit()

        return result.rowcount

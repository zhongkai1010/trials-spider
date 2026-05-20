"""ctr_trials -- Repository

ChiCTR 临床试验主表 CRUD,状态管理,下载/更新/删除状态控制.

迁移自 ``apps/chictr/database/trials.py``.

"""

from typing import List, Optional

from databse.models import CTRTrial
from databse.repositories.base import BaseRepository


class CTRTrialsRepository(BaseRepository[CTRTrial]):
    model = CTRTrial

    def exists_by_registration_number(self, reg: str) -> bool:

        return self.exists(registration_number=(reg or "").strip())

    def get_by_registration_number(self, reg: str) -> Optional[CTRTrial]:

        return self.get_or_none(registration_number=reg)

    def get_by_trial_id(self, trial_id: str) -> Optional[CTRTrial]:

        return self.get_or_none(trial_id=trial_id)

    def count_is_update_zero(self) -> int:
        return self.count(is_update=0)

    def count_delete_status_zero(self) -> int:
        return self.count(delete_status=0)

    def count_is_update_one_and_delete_status_not_two(self) -> int:
        return self.session.query(self.model).filter(self.model.is_update == 1, self.model.delete_status != 2).count()

    def get_undownloaded(self, limit: int = 100, offset: int = 0) -> List[CTRTrial]:
        return (
            self.session.query(self.model)
            .filter(
                self.model.is_download == 0,
                self.model.trial_id.isnot(None),
                self.model.trial_id != "",
            )
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )

    def get_unupdated(self, limit: int = 100, offset: int = 0) -> List[CTRTrial]:

        return (
            self.session.query(self.model)
            .filter(
                self.model.is_update == 0,
                self.model.history_url.isnot(None),
                self.model.history_url != "",
            )
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )

    def get_unchecked_delete_status(self, limit: int = 100, offset: int = 0) -> List[CTRTrial]:

        return (
            self.session.query(self.model)
            .filter(
                self.model.delete_status == 0,
                self.model.trial_id.isnot(None),
                self.model.trial_id != "",
                self.model.registration_number != "",
            )
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )

    def insert(
        self,
        registration_number: str,
        research_title: Optional[str] = None,
        institution: Optional[str] = None,
        trial_id: Optional[str] = None,
        research_type: Optional[str] = None,
        registration_time: Optional[str] = None,
        history_url: Optional[str] = None,
    ) -> None:
        """插入一条记录."""
        self.session.add(
            self.model(
                registration_number=(registration_number or "").strip(),
                research_title=research_title or None,
                institution=institution or None,
                trial_id=trial_id or None,
                research_type=research_type or None,
                registration_time=registration_time or None,
                history_url=history_url or None,
            )
        )
        self.session.commit()

    def update_by_registration_number(
        self,
        registration_number: str,
        research_title: Optional[str] = None,
        institution: Optional[str] = None,
        trial_id: Optional[str] = None,
        research_type: Optional[str] = None,
        registration_time: Optional[str] = None,
        history_url: Optional[str] = None,
    ) -> None:
        """按登记号更新可更新字段.None 表示不更新该字段."""
        rn = (registration_number or "").strip()
        if not rn:
            return
        existing = self.get_or_none(registration_number=rn)
        if not existing:
            return
        if research_title is not None:
            setattr(existing, "research_title", research_title)
        if institution is not None:
            setattr(existing, "institution", institution)
        if trial_id is not None:
            setattr(existing, "trial_id", trial_id)
        if research_type is not None:
            setattr(existing, "research_type", research_type)
        if registration_time is not None:
            setattr(existing, "registration_time", registration_time)
        if history_url is not None:
            setattr(existing, "history_url", history_url)
        self.session.commit()

    def set_is_update(self, row_id: int, is_update: int = 1) -> int:

        existing = self.session.get(self.model, row_id)
        if not existing:
            return 0
        setattr(existing, "is_update", is_update)
        self.session.commit()
        return 1

    def batch_set_is_update(self, ids: List[int], is_update: int = 1) -> int:

        if not ids:
            return 0
        count = 0
        for rid in ids:
            existing = self.session.get(self.model, rid)
            if existing:
                setattr(existing, "is_update", is_update)
                count += 1
        self.session.commit()
        return count

    def batch_update_is_download_by_trial_id(self, trial_ids: List[str], is_download: int = 1) -> int:

        if not trial_ids:
            return 0
        count = 0
        for tid in trial_ids:
            existing = self.session.query(self.model).filter(self.model.trial_id == tid).first()
            if existing:
                setattr(existing, "is_download", is_download)
                count += 1
        self.session.commit()
        return count

    def set_delete_status(self, row_id: int, delete_status: int) -> int:

        existing = self.session.get(self.model, row_id)
        if not existing:
            return 0
        setattr(existing, "delete_status", delete_status)
        self.session.commit()
        return 1

    def reset_all_is_update_to_zero(self) -> int:
        """TBD."""
        count = self.session.query(self.model).count()
        self.session.query(self.model).update({"is_update": 0})
        self.session.commit()
        return count

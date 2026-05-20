"""ctr_trials_changes -- Repository

ChiCTR 历史版本记录表 CRUD用于 change_scraper,change_download 等 worker

迁移自 ``apps/chictr/database/trials_changes.py``

"""

from typing import Any, Dict, List

from databse.models import CTRTrialChange
from databse.repositories.base import BaseRepository


class CTRTrialsChangesRepository(BaseRepository[CTRTrialChange]):
    model = CTRTrialChange

    def list_by_registration_number(self, reg: str) -> List[CTRTrialChange]:

        return self.list_by(registration_number=reg, limit=-1)

    def exists_by_keys(self, registration_number: str, version_time: str) -> bool:

        return self.exists(
            registration_number=(registration_number or "").strip(),
            version_time=(version_time or "").strip(),
        )

    def insert(
        self,
        registration_number: str,
        version_time: str,
        file_url: str = "",
        is_download: int = 0,
    ) -> bool:
        """插入一条历史版本记录.

        同 (registration_number, version_time) 已存在则跳过.

        Args:
            registration_number: 备案号
            version_time: 版本时间
            file_url: 文件链接
            is_download: 下载标记

        Returns:
            True 表示已插入, False 表示已存在跳过
        """
        reg = (registration_number or "").strip()
        vt = (version_time or "").strip()
        if not reg:
            return False

        if self.exists_by_keys(reg, vt):
            return False

        self.session.add(
            self.model(
                registration_number=reg,
                version_time=vt,
                file_url=(file_url or "").strip(),
                is_download=is_download,
            )
        )
        self.session.commit()
        return True

    def get_undownloaded(self, limit: int, offset: int = 0) -> List[Dict[str, Any]]:
        """TBD."""
        rows = (
            self.session.query(self.model)
            .filter(self.model.is_download == 0)
            .order_by(self.model.id)
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "version_time": r.version_time,
                "file_url": r.file_url,
            }
            for r in rows
        ]

    def set_is_download_by_id(self, row_id: int, is_download: int = 1) -> int:
        """TBD."""
        existing = self.session.get(self.model, row_id)
        if not existing:
            return 0
        setattr(existing, "is_download", is_download)
        self.session.commit()
        return 1

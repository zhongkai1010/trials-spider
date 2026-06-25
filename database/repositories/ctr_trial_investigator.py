"""ctr_trial_investigator -- Repository

ChiCTR 研究者表插入按 (registration_number, institution_name, investigator_name) 唯一

迁移自 ``apps/chictr/database/trials_investigators.py``

"""

from typing import Any

from sqlalchemy import func

from database.models import CTRTrialInvestigator
from database.repositories.base import BaseRepository


class CTRTrialInvestigatorRepository(BaseRepository[CTRTrialInvestigator]):
    model = CTRTrialInvestigator

    def get_all_id_bounds(self) -> tuple[int, int] | None:
        """获取全部记录的最小和最大 id."""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_all_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内的真实记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def fetch_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[CTRTrialInvestigator]:
        """按 id keyset 窗口读取 ORM 记录."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

    def list_by_registration_number(self, reg: str) -> list[CTRTrialInvestigator]:
        """按登记号查询研究者列表。"""
        return self.list_by(registration_number=reg, limit=-1)

    def insert(
        self,
        registration_number: str,
        institution_name: str,
        investigator_name: str,
        phone: str = "",
        fax: str = "",
        email: str = "",
        country: str = "",
        province: str = "",
        city: str = "",
        district: str = "",
        address: str = "",
    ) -> bool:
        """插入一条研究者记录.同唯一键已存在则忽略.

        Returns:
            True=已插入, False=已存在
        """
        data = {
            "registration_number": registration_number or "",
            "institution_name": institution_name or "",
            "investigator_name": investigator_name or "",
            "phone": phone or "",
            "fax": fax or "",
            "email": email or "",
            "country": country or "",
            "province": province or "",
            "city": city or "",
            "district": district or "",
            "address": address or "",
        }
        unique_keys = ["registration_number", "institution_name", "investigator_name"]
        w, _ = self.batch_upsert([data], unique_keys=unique_keys)
        return w > 0

    def _processable_filter(self):
        """可写入研究者汇总表的有效记录过滤条件."""
        m = self.model
        return (
            func.trim(func.coalesce(m.registration_number, "")) != "",
            func.trim(func.coalesce(m.institution_name, "")) != "",
            func.trim(func.coalesce(m.investigator_name, "")) != "",
        )

    def count_processable(self) -> int:
        """统计可处理的 CTR 研究者记录数."""
        return self.session.query(self.model).filter(*self._processable_filter()).count()

    def get_processable_id_bounds(self) -> tuple[int, int] | None:
        """获取可处理 CTR 研究者记录的最小和最大 id。"""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).filter(*self._processable_filter()).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_processable_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内真实可处理的 CTR 研究者记录数。"""
        return (
            self.session.query(self.model)
            .filter(
                *self._processable_filter(),
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def fetch_processable_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        """按 id keyset 窗口读取可处理的 CTR 研究者记录。"""
        rows = (
            self.session.query(self.model)
            .filter(
                *self._processable_filter(),
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "investigator_name": r.investigator_name,
                "phone": r.phone,
                "fax": r.fax,
                "email": r.email,
                "country": r.country,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "address": r.address,
            }
            for r in rows
        ]

    def fetch_processable_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """分页读取可处理的 CTR 研究者记录."""
        rows = self.session.query(self.model).filter(*self._processable_filter()).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "id": r.id,
                "registration_number": r.registration_number,
                "institution_name": r.institution_name,
                "investigator_name": r.investigator_name,
                "phone": r.phone,
                "fax": r.fax,
                "email": r.email,
                "country": r.country,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "address": r.address,
            }
            for r in rows
        ]

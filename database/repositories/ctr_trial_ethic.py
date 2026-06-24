"""ctr_trial_ethic -- Repository

ChiCTR 伦理委员会表插入按 (registration_number, ethic_committee_name) 唯一
"""

from typing import Any

from sqlalchemy import func

from database.models import CTRTrialEthic
from database.repositories.base import BaseRepository


class CTRTrialEthicRepository(BaseRepository[CTRTrialEthic]):
    model = CTRTrialEthic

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
    ) -> list[CTRTrialEthic]:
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

    def fetch_range(self, offset: int, limit: int) -> list[dict[str, Any]]:
        """按 ``[offset, offset+limit)`` 区间分页查询。

        Args:
            offset: 起始偏移量
            limit: 查询条数

        Returns:
            每行为 ethic_committee_* 相关字段的 dict。
        """
        rows = self.session.query(self.model).order_by(self.model.id).offset(offset).limit(limit).all()
        return [
            {
                "registration_number": r.registration_number,
                "ethic_committee_name": r.ethic_committee_name,
                "ethic_committee_name_en": r.ethic_committee_name_en,
                "ethic_committee_approved": r.ethic_committee_approved,
                "ethic_committee_approved_en": r.ethic_committee_approved_en,
                "ethic_committee_no": r.ethic_committee_no,
                "ethic_committee_file": r.ethic_committee_file,
                "ethic_committee_approval_date": r.ethic_committee_approval_date,
                "ethic_committee_contact_name": r.ethic_committee_contact_name,
                "ethic_committee_contact_name_en": r.ethic_committee_contact_name_en,
                "ethic_committee_contact_address": r.ethic_committee_contact_address,
                "ethic_committee_contact_address_en": r.ethic_committee_contact_address_en,
                "ethic_committee_contact_phone": r.ethic_committee_contact_phone,
                "ethic_committee_contact_email": r.ethic_committee_contact_email,
            }
            for r in rows
        ]

    def insert(
        self,
        registration_number: str,
        ethic_committee_name: str = "",
        ethic_committee_name_en: str = "",
        ethic_committee_approved: str = "",
        ethic_committee_approved_en: str = "",
        ethic_committee_no: str = "",
        ethic_committee_file: str = "",
        ethic_committee_approval_date: str = "",
        ethic_committee_contact_name: str = "",
        ethic_committee_contact_name_en: str = "",
        ethic_committee_contact_address: str = "",
        ethic_committee_contact_address_en: str = "",
        ethic_committee_contact_phone: str = "",
        ethic_committee_contact_email: str = "",
    ) -> bool:
        """插入一条伦理委员会记录,同唯一键已存在则忽略.

        Returns:
            True=已插入, False=已存在
        """
        data = {
            "registration_number": registration_number or "",
            "ethic_committee_name": ethic_committee_name or "",
            "ethic_committee_name_en": ethic_committee_name_en or "",
            "ethic_committee_approved": ethic_committee_approved or "",
            "ethic_committee_approved_en": ethic_committee_approved_en or "",
            "ethic_committee_no": ethic_committee_no or "",
            "ethic_committee_file": ethic_committee_file or "",
            "ethic_committee_approval_date": ethic_committee_approval_date or "",
            "ethic_committee_contact_name": ethic_committee_contact_name or "",
            "ethic_committee_contact_name_en": ethic_committee_contact_name_en or "",
            "ethic_committee_contact_address": ethic_committee_contact_address or "",
            "ethic_committee_contact_address_en": ethic_committee_contact_address_en or "",
            "ethic_committee_contact_phone": ethic_committee_contact_phone or "",
            "ethic_committee_contact_email": ethic_committee_contact_email or "",
        }
        unique_keys = ["registration_number", "ethic_committee_name"]
        w, _ = self.batch_upsert([data], unique_keys=unique_keys)
        return w > 0

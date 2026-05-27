"""ctr_trial_ethic -- Repository

ChiCTR 伦理委员会表插入按 (registration_number, ethic_committee_name) 唯一
"""

from typing import Any, Dict, List

from databse.models import CTRTrialEthic
from databse.repositories.base import BaseRepository


class CTRTrialEthicRepository(BaseRepository[CTRTrialEthic]):
    model = CTRTrialEthic

    def fetch_range(self, offset: int, limit: int) -> List[Dict[str, Any]]:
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

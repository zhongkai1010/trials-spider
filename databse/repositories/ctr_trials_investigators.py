"""ctr_trials_investigators -- Repository

ChiCTR 研究者表插入按 (registration_number, institution_name, investigator_name) 唯一

迁移自 ``apps/chictr/database/trials_investigators.py``

"""

from typing import Any, Dict, List

from sqlalchemy import func

from databse.models import CTRTrialInvestigator
from databse.repositories.base import BaseRepository


class CTRTrialsInvestigatorsRepository(BaseRepository[CTRTrialInvestigator]):
    model = CTRTrialInvestigator

    def list_by_registration_number(self, reg: str) -> List[CTRTrialInvestigator]:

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

    def fetch_processable_range(self, offset: int, limit: int) -> List[Dict[str, Any]]:
        """分页读取可处理的 CTR 研究者记录."""
        rows = (
            self.session.query(self.model)
            .filter(*self._processable_filter())
            .order_by(self.model.id)
            .offset(offset)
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

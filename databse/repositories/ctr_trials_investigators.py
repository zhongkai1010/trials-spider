"""ctr_trials_investigators -- Repository

ChiCTR 研究者表插入按 (registration_number, institution_name, investigator_name) 唯一

迁移自 ``apps/chictr/database/trials_investigators.py``

"""

from typing import List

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

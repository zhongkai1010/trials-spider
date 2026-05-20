"""ctr_trials_institutions -- Repository

ChiCTR 参与机构表插入按 (registration_number, institution_name) 唯一

迁移自 ``apps/chictr/database/trials_institutions.py``

"""

from typing import List

from databse.models import CTRTrialInstitution
from databse.repositories.base import BaseRepository


class CTRTrialsInstitutionsRepository(BaseRepository[CTRTrialInstitution]):
    model = CTRTrialInstitution

    def list_by_registration_number(self, reg: str) -> List[CTRTrialInstitution]:

        return self.list_by(registration_number=reg, limit=-1)

    def exists_by_keys(self, registration_number: str, institution_name: str) -> bool:

        return self.exists(registration_number=registration_number, institution_name=institution_name)

    def insert(
        self,
        registration_number: str,
        institution_name: str,
        organization_level: str = "",
        country: str = "",
        province: str = "",
        city: str = "",
        district: str = "",
        address: str = "",
        is_lead_unit: int = 0,
    ) -> bool:
        """插入一条参与机构记录.已存在则忽略.

        Returns:
            True=已插入 False=已存在
        """
        if not registration_number or not institution_name:
            return False

        if self.exists_by_keys(registration_number, institution_name):
            return False

        self.session.add(
            self.model(
                registration_number=registration_number,
                institution_name=institution_name,
                organization_level=organization_level or "",
                country=country or "",
                province=province or "",
                city=city or "",
                district=district or "",
                address=address or "",
                is_lead_unit=is_lead_unit,
            )
        )

        self.session.commit()

        return True

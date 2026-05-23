"""ctr_trials_diseases -- Repository

ChiCTR 目标疾病表插入按 (registration_number, target_disease) 唯一
"""

from databse.models import CTRTrialDisease
from databse.repositories.base import BaseRepository


class CTRTrialsDiseasesRepository(BaseRepository[CTRTrialDisease]):
    model = CTRTrialDisease

    def insert(
        self,
        registration_number: str,
        target_disease: str = "",
        target_disease_en: str = "",
        target_disease_code: str = "",
        target_disease_code_en: str = "",
    ) -> bool:
        """插入一条目标疾病记录,同唯一键已存在则忽略.

        Returns:
            True=已插入, False=已存在
        """
        data = {
            "registration_number": registration_number or "",
            "target_disease": target_disease or "",
            "target_disease_en": target_disease_en or "",
            "target_disease_code": target_disease_code or "",
            "target_disease_code_en": target_disease_code_en or "",
            "is_sync": 0,
            "is_update": 0,
            "delete_status": 0,
        }
        unique_keys = ["registration_number", "target_disease"]
        w, _ = self.batch_upsert([data], unique_keys=unique_keys)
        return w > 0

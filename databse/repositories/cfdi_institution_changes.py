"""cfdi_institution_changes -- Repository

变更记录按 (registration_number, source_time, compare_time) upsert

迁移自 ``apps/cfdi/database/cfdi_institution_changes.py``

"""

from typing import Any, Dict

from databse.models import CFDIInstitutionChange
from databse.repositories.base import BaseRepository


class CFDIInstitutionChangesRepository(BaseRepository[CFDIInstitutionChange]):
    model = CFDIInstitutionChange

    def exists_by_keys(self, reg: str, source_time: str, compare_time: str) -> bool:

        return self.exists(registration_number=reg, source_time=source_time, compare_time=compare_time)

    def upsert(self, row: Dict[str, Any]) -> None:
        rn = (row.get("registration_number") or "").strip()
        st = row.get("source_time") or ""
        ct = row.get("compare_time") or ""
        if not rn:
            return

        is_sync = 1 if int(row.get("is_sync") or 0) == 1 else 0

        # 映射所有字段
        field_map = {
            "original_path_file": "original_path_file",
            "compare_path_file": "compare_path_file",
            "institution_name_old": "institution_name_old",
            "institution_name_new": "institution_name_new",
            "institution_level_old": "institution_level_old",
            "institution_level_new": "institution_level_new",
            "address_old": "address_old",
            "address_new": "address_new",
            "other_address_old": "other_address_old",
            "other_address_new": "other_address_new",
            "contact_person_old": "contact_person_old",
            "contact_person_new": "contact_person_new",
            "contact_info_old": "contact_info_old",
            "contact_info_new": "contact_info_new",
            "first_registration_time_old": "first_registration_time_old",
            "first_registration_time_new": "first_registration_time_new",
            "registration_time_old": "registration_time_old",
            "registration_time_new": "registration_time_new",
            "registration_status_old": "registration_status_old",
            "registration_status_new": "registration_status_new",
            "registered_specialty_and_principal_investigator_old": (
                "registered_specialty_and_principal_investigator_old"
            ),
            "registered_specialty_and_principal_investigator_new": (
                "registered_specialty_and_principal_investigator_new"
            ),
            "supervision_inspection_info_old": "supervision_inspection_info_old",
            "supervision_inspection_info_new": "supervision_inspection_info_new",
        }

        existing = self.get_or_none(registration_number=rn, source_time=st, compare_time=ct)
        if existing:
            for model_key in field_map.values():
                val = row.get(model_key)
                if val is not None:
                    setattr(existing, model_key, val)
            setattr(existing, "is_sync", is_sync)
            self.session.commit()
        else:
            kwargs = {"registration_number": rn, "source_time": st, "compare_time": ct, "is_sync": is_sync}
            for model_key in field_map.values():
                val = row.get(model_key)
                if val is not None:
                    kwargs[model_key] = val
            self.session.add(self.model(**kwargs))
            self.session.commit()

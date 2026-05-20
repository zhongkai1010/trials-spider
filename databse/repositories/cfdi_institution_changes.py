"""cfdi_institution_changes -- Repository"""

from databse.models import CFDIInstitutionChange
from databse.repositories.base import BaseRepository


class CFDIInstitutionChangesRepository(BaseRepository[CFDIInstitutionChange]):
    model = CFDIInstitutionChange

    def exists_by_keys(self, reg: str, source_time: str, compare_time: str) -> bool:
        return self.exists(registration_number=reg, source_time=source_time, compare_time=compare_time)

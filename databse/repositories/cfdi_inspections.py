"""cfdi_inspections -- Repository"""

from typing import List

from databse.models import CFDIInspection
from databse.repositories.base import BaseRepository


class CFDIInspectionsRepository(BaseRepository[CFDIInspection]):
    model = CFDIInspection

    def list_by_registration_number(self, reg: str) -> List[CFDIInspection]:
        return self.list_by(registration_number=reg, limit=-1)

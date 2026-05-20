"""cfdi_investigators -- Repository"""

from typing import List

from databse.models import CFDIInvestigator
from databse.repositories.base import BaseRepository


class CFDIInvestigatorsRepository(BaseRepository[CFDIInvestigator]):
    model = CFDIInvestigator

    def list_by_registration_number(self, reg: str) -> List[CFDIInvestigator]:
        return self.list_by(registration_number=reg, limit=-1)

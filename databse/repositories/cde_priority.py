"""cde_priority -- Repository"""

from typing import Optional

from databse.models import CDEPriority
from databse.repositories.base import BaseRepository


class CDEPriorityRepository(BaseRepository[CDEPriority]):
    model = CDEPriority

    def get_by_prid_code(self, code: str) -> Optional[CDEPriority]:
        return self.get_or_none(prid_code=code)

    def get_by_accept_id(self, accept_id: str) -> Optional[CDEPriority]:
        return self.get_or_none(accept_id=accept_id)

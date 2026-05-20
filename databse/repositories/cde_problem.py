"""cde_problem -- Repository"""

from typing import Optional

from databse.models import CDEProblem
from databse.repositories.base import BaseRepository


class CDEProblemRepository(BaseRepository[CDEProblem]):
    model = CDEProblem

    def get_by_id_code(self, code: str) -> Optional[CDEProblem]:
        return self.get_or_none(id_code=code)

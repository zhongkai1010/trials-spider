"""region_xzqh_mca -- Repository"""

from typing import List, Optional

from databse.models import RegionXzqhMca
from databse.repositories.base import BaseRepository


class RegionXzqhMcaRepository(BaseRepository[RegionXzqhMca]):
    model = RegionXzqhMca

    def list_by_province(self, province: str) -> List[RegionXzqhMca]:
        return self.list_by(province=province, limit=-1)

    def get_by_admin_division_code(self, code: str) -> Optional[RegionXzqhMca]:
        return self.get_or_none(admin_division_code=code)

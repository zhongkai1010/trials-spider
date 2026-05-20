"""region_dmfw_mca -- Repository"""

from typing import List, Optional

from databse.models import RegionDmfwMca
from databse.repositories.base import BaseRepository


class RegionDmfwMcaRepository(BaseRepository[RegionDmfwMca]):
    model = RegionDmfwMca

    def get_by_code(self, code: str) -> Optional[RegionDmfwMca]:
        return self.get_or_none(code=code)

    def list_by_level(self, level: str, limit: int = -1) -> List[RegionDmfwMca]:
        return self.list_by(level=level, limit=limit if limit > 0 else 10000)

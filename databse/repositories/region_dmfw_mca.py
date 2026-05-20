"""region_dmfw_mca -- Repository

迁移自 ``apps/region/database/region_dmfw_mca.py``

"""

from typing import Any, Dict, List, Optional, Set

from databse.models import RegionDmfwMca
from databse.repositories.base import BaseRepository


class RegionDmfwMcaRepository(BaseRepository[RegionDmfwMca]):
    model = RegionDmfwMca

    def get_by_code(self, code: str) -> Optional[RegionDmfwMca]:

        return self.get_or_none(code=code)

    def list_by_level(self, level: str, limit: int = -1) -> List[RegionDmfwMca]:

        return self.list_by(level=level, limit=limit if limit > 0 else 10000)

    def get_rows_by_level(self, level: int) -> List[Dict[str, Any]]:

        rows = self.session.query(self.model).filter(self.model.level == str(level)).all()
        return [
            {
                "code": r.code or "",
                "province": r.province or "",
                "city": r.city or "",
                "district": r.district or "",
                "street": r.street or "",
            }
            for r in rows
        ]

    def insert_many(self, rows: List[Dict[str, Any]]) -> int:

        if not rows:
            return 0
        seen: Set[str] = set()
        count = 0
        for r in rows:
            code = str(r.get("code") or "").strip()
            if not code or code in seen:
                continue
            seen.add(code)
            existing = self.get_or_none(code=code)
            if existing:
                continue
            level_val = r.get("level")
            self.session.add(
                self.model(
                    code=code,
                    level=str(level_val) if level_val is not None else "",
                    type=str(r.get("type") or ""),
                    province=str(r.get("province") or ""),
                    city=str(r.get("city") or ""),
                    district=str(r.get("district") or ""),
                    street=str(r.get("street") or ""),
                )
            )
            count += 1
        self.session.commit()
        return count

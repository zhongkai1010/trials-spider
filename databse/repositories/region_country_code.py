"""region_country_code -- Repository

国家代码表按 name_zh 唯一 upsert

迁移自 ``apps/region/database/region_country_code.py``

"""

from typing import Any, Dict, List, Optional, Tuple

from databse.models import RegionCountryCode
from databse.repositories.base import BaseRepository


class RegionCountryCodeRepository(BaseRepository[RegionCountryCode]):
    model = RegionCountryCode

    def get_by_iso2(self, iso2: str) -> Optional[RegionCountryCode]:

        return self.get_or_none(iso2=iso2)

    def get_by_iso3(self, iso3: str) -> Optional[RegionCountryCode]:

        return self.get_or_none(iso3=iso3)

    def get_by_numeric_code(self, code: str) -> Optional[RegionCountryCode]:

        return self.get_or_none(numeric_code=code)

    def get_by_name_zh(self, name_zh: str) -> Optional[RegionCountryCode]:

        return self.get_or_none(name_zh=name_zh)

    def upsert_many(self, rows: List[Dict[str, Any]]) -> Tuple[int, int]:
        """按中文简称（name_zh）唯一 upsert.

        Args:
            rows: 字典列表

        Returns:
            (新增条数, 更新条数)
        """
        if not rows:
            return 0, 0
        inserted = 0
        updated = 0
        for r in rows:
            name_zh = (r.get("name_zh") or "").strip()
            if not name_zh:
                continue
            existing = self.get_or_none(name_zh=name_zh)
            if existing:
                for field in (
                    "name_en",
                    "iso2",
                    "iso3",
                    "numeric_code",
                    "phone_code",
                    "domain_suffix",
                    "remark",
                    "icon",
                ):
                    if field in r:
                        setattr(existing, field, r[field] or "")
                updated += 1
            else:
                self.session.add(
                    self.model(
                        name_zh=name_zh,
                        name_en=r.get("name_en") or "",
                        iso2=r.get("iso2") or "",
                        iso3=r.get("iso3") or "",
                        numeric_code=r.get("numeric_code") or "",
                        phone_code=r.get("phone_code") or "",
                        domain_suffix=r.get("domain_suffix") or "",
                        remark=r.get("remark") or "",
                        icon=r.get("icon") or "",
                    )
                )
                inserted += 1
        self.session.commit()
        return inserted, updated

    def count_all(self) -> int:
        """TBD."""
        return super().count_all()

    def get_basic_rows(self) -> List[Dict[str, Any]]:
        """TBD."""
        rows = self.session.query(self.model).all()
        return [
            {
                "name_zh": r.name_zh,
                "name_en": r.name_en,
                "iso2": r.iso2,
                "iso3": r.iso3,
                "numeric_code": r.numeric_code,
                "phone_code": r.phone_code,
                "domain_suffix": r.domain_suffix,
            }
            for r in rows
        ]

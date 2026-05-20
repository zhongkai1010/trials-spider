"""region_country_code -- Repository"""

from typing import Optional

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

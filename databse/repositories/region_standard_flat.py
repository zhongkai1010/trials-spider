"""region_standard_flat -- Repository"""

from typing import List

from sqlalchemy import select

from databse.models import RegionStandardFlat
from databse.repositories.base import BaseRepository


class RegionStandardFlatRepository(BaseRepository[RegionStandardFlat]):
    model = RegionStandardFlat

    def list_by_province(self, province: str) -> List[RegionStandardFlat]:
        return self.list_by(province_name=province, limit=-1)

    def list_by_city(self, city: str) -> List[RegionStandardFlat]:
        return self.list_by(city_name=city, limit=-1)

    def search_by_keyword(self, keyword: str, limit: int = 20) -> List[RegionStandardFlat]:
        stmt = select(self.model).where(self.model.search_keywords.like(f"%{keyword}%")).limit(limit)

        return list(self.session.execute(stmt).scalars().all())

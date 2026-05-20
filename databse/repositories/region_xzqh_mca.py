"""region_xzqh_mca -- Repository

迁移自 ``apps/region/database/region_xzqh_mca.py``

"""

from typing import Any, Dict, List, Optional

from databse.models import RegionXzqhMca
from databse.repositories.base import BaseRepository


class RegionXzqhMcaRepository(BaseRepository[RegionXzqhMca]):
    model = RegionXzqhMca

    def list_by_province(self, province: str) -> List[RegionXzqhMca]:
        return self.list_by(province=province, limit=-1)

    def get_by_admin_division_code(self, code: str) -> Optional[RegionXzqhMca]:
        return self.get_or_none(admin_division_code=code)

    def insert_many(self, rows: List[Dict[str, Any]]) -> int:
        """批量插入 region_xzqh_mca, 已存在则忽略. 返回实际插入条数."""
        if not rows:
            return 0
        count = 0
        for r in rows:
            row_tuple = (
                str(r.get("province") or ""),
                str(r.get("prefecture") or ""),
                str(r.get("county") or ""),
                str(r.get("seat") or ""),
                str(r.get("admin_level") or ""),
                str(r.get("type") or ""),
                str(r.get("population") or ""),
                str(r.get("area") or ""),
                str(r.get("area_code") or ""),
                str(r.get("postal_code") or ""),
                str(r.get("admin_division_code") or ""),
            )
            existing = self.get_or_none(
                province=row_tuple[0],
                prefecture=row_tuple[1],
                county=row_tuple[2],
                seat=row_tuple[3],
                admin_level=row_tuple[4],
            )
            if existing:
                continue
            self.session.add(
                self.model(
                    province=row_tuple[0],
                    prefecture=row_tuple[1],
                    county=row_tuple[2],
                    seat=row_tuple[3],
                    admin_level=row_tuple[4],
                    type=row_tuple[5],
                    population=row_tuple[6],
                    area=row_tuple[7],
                    area_code=row_tuple[8],
                    postal_code=row_tuple[9],
                    admin_division_code=row_tuple[10],
                )
            )
            count += 1
        self.session.commit()
        return count

    def get_distinct_provinces(self) -> List[Dict[str, Any]]:
        """TBD."""
        from sqlalchemy import distinct

        rows = self.session.query(distinct(self.model.province)).filter(self.model.province != "").all()
        return [{"province": r[0]} for r in rows if r[0]]

    def get_distinct_prefectures_by_province(self, province_raw: str) -> List[Dict[str, Any]]:
        """TBD."""
        from sqlalchemy import distinct

        rows = (
            self.session.query(distinct(self.model.prefecture))
            .filter(
                self.model.province == province_raw,
                self.model.prefecture != "",
            )
            .all()
        )
        return [{"prefecture": r[0]} for r in rows if r[0]]

    def get_distinct_counties_by_province_prefecture(
        self, province_raw: str, prefecture_raw: str
    ) -> List[Dict[str, Any]]:
        from sqlalchemy import distinct

        rows = (
            self.session.query(distinct(self.model.county))
            .filter(
                self.model.province == province_raw,
                self.model.prefecture == prefecture_raw,
                self.model.county != "",
            )
            .all()
        )
        return [{"county": r[0]} for r in rows if r[0]]

    def get_postal_code_for_city(self, *, province_raw: str, prefecture_raw: str) -> str:
        """TBD."""
        row = (
            self.session.query(self.model)
            .filter(
                self.model.province.like(f"{province_raw}%"),
                self.model.prefecture == prefecture_raw,
                self.model.postal_code != "",
            )
            .first()
        )
        return str(getattr(row, "postal_code") or "").strip() if row else ""

    def get_postal_code_for_district(self, *, province_raw: str, prefecture_raw: str, county_raw: str) -> str:
        """TBD."""
        row = (
            self.session.query(self.model)
            .filter(
                self.model.province.like(f"{province_raw}%"),
                self.model.prefecture == prefecture_raw,
                self.model.county == county_raw,
                self.model.postal_code != "",
            )
            .first()
        )
        return str(getattr(row, "postal_code") or "").strip() if row else ""

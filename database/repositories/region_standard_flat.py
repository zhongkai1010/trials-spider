"""region_standard_flat -- Repository

迁移自 ``apps/region/database/region_standard_flat.py``

"""

import json
import logging
from typing import Any, Optional

from sqlalchemy import select

from database.models import RegionStandardFlat
from database.repositories.base import BaseRepository

COUNTRY_NAME_CHINA = "中国"
TARGET_LEVEL_PROVINCE = "province"
TARGET_LEVEL_CITY = "city"
TARGET_LEVEL_DISTRICT = "district"
TARGET_LEVEL_STREET = "street"


class RegionStandardFlatRepository(BaseRepository[RegionStandardFlat]):
    model = RegionStandardFlat

    def list_by_province(self, province: str) -> list[RegionStandardFlat]:

        return self.list_by(province_name=province, limit=-1)

    def list_by_city(self, city: str) -> list[RegionStandardFlat]:

        return self.list_by(city_name=city, limit=-1)

    def search_by_keyword(self, keyword: str, limit: int = 20) -> list[RegionStandardFlat]:

        stmt = select(self.model).where(self.model.search_keywords.like(f"%{keyword}%")).limit(limit)

        return list(self.session.execute(stmt).scalars().all())

    def upsert(
        self,
        row: dict[str, Any],
        logger: Optional[logging.Logger] = None,
    ) -> str:
        """根据路径尝试插入 region_standard_flat, 若已存在则跳过（不更新）.

        Args:
            row: 统一格式的字典
            logger: 日志记录器

        Returns:
            "inserted" 表示成功插入, "skipped" 表示已存在跳过
        """
        target_level = (row.get("target_level") or "").strip()
        target_name = (row.get("target_name") or "").strip()
        if not target_level or not target_name:
            if logger:
                logger.debug("  跳过写入: 缺少 target_level/target_name => {}", row)
            return "skipped"

        country_name = row.get("country_name") or ""
        province_name = row.get("province_name") or ""
        city_name = row.get("city_name") or ""
        district_name = row.get("district_name") or ""
        street_name = row.get("street_name") or ""

        existing = self.get_or_none(
            country_name=country_name,
            province_name=province_name,
            city_name=city_name,
            district_name=district_name,
            street_name=street_name,
        )
        if existing:
            return "skipped"

        search_keywords = row.get("search_keywords") or []
        if isinstance(search_keywords, str):
            search_keywords_json = search_keywords
        else:
            search_keywords_json = json.dumps(search_keywords, ensure_ascii=False)

        self.session.add(
            self.model(
                target_name=target_name,
                target_level=target_level,
                ad_code=row.get("ad_code") or "",
                country_name=country_name,
                province_name=province_name,
                city_name=city_name,
                district_name=district_name,
                street_name=street_name,
                full_path=row.get("full_path") or "",
                search_keywords=search_keywords_json,
                iso2_code=row.get("iso2_code") or "",
                iso3_code=row.get("iso3_code") or "",
                postal_code=row.get("postal_code") or "",
                source_type=row.get("source_type") or "",
                admin_type=row.get("admin_type") or "",
            )
        )
        self._finalize(commit=True)
        return "inserted"

    def get_id_by_path(
        self,
        *,
        country_name: str,
        province_name: str,
        city_name: str,
        district_name: str,
        street_name: str,
    ) -> Optional[int]:
        """根据路径查询 region_standard_flat 的 id, 若不存在返回 None."""
        inst = self.get_or_none(
            country_name=country_name,
            province_name=province_name,
            city_name=city_name,
            district_name=district_name,
            street_name=street_name,
        )
        return int(getattr(inst, "id")) if inst is not None else None

    def get_id_by_target_level_path(
        self,
        *,
        target_level: str,
        country_name: str = COUNTRY_NAME_CHINA,
        province_name: str,
        city_name: str = "",
        district_name: str = "",
        street_name: str = "",
    ) -> Optional[int]:
        """按 target_level 的路径规则查询 id."""
        if target_level == TARGET_LEVEL_PROVINCE:
            inst = self.get_or_none(country_name=country_name, target_level=target_level, province_name=province_name)
        elif target_level == TARGET_LEVEL_CITY:
            inst = self.get_or_none(
                country_name=country_name,
                target_level=target_level,
                province_name=province_name,
                city_name=city_name,
            )
        elif target_level == TARGET_LEVEL_DISTRICT:
            inst = self.get_or_none(
                country_name=country_name,
                target_level=target_level,
                province_name=province_name,
                city_name=city_name,
                district_name=district_name,
            )
        elif target_level == TARGET_LEVEL_STREET:
            inst = self.get_or_none(
                country_name=country_name,
                target_level=target_level,
                province_name=province_name,
                city_name=city_name,
                district_name=district_name,
                street_name=street_name,
            )
        else:
            return None
        return int(getattr(inst, "id")) if inst is not None else None

    def update_code_and_type(self, *, row_id: int, ad_code: str, admin_type: str) -> None:
        """TBD."""
        inst = self.session.get(self.model, row_id)
        if inst:
            setattr(inst, "ad_code", ad_code)
            setattr(inst, "admin_type", admin_type)
            self._finalize(commit=True)

    def update_postal_code(self, *, row_id: int, postal_code: str) -> None:
        """TBD."""
        if not postal_code:
            return
        inst = self.session.get(self.model, row_id)
        if inst:
            setattr(inst, "postal_code", postal_code)
            self._finalize(commit=True)

    def iter_city_and_district(self) -> list[dict[str, Any]]:
        """TBD."""
        rows = self.session.query(self.model).filter(self.model.target_level.in_(["city", "district"])).all()
        return [
            {
                "id": r.id,
                "target_level": r.target_level,
                "province_name": r.province_name,
                "city_name": r.city_name,
                "district_name": r.district_name,
            }
            for r in rows
        ]

    def get_all_rows(self) -> list[dict[str, Any]]:
        """TBD."""
        rows = (
            self.session.query(self.model)
            .order_by(
                self.model.country_name,
                self.model.province_name,
                self.model.city_name,
                self.model.district_name,
                self.model.street_name,
                self.model.target_level,
                self.model.target_name,
            )
            .all()
        )
        return [
            {
                "id": r.id,
                "target_name": r.target_name,
                "target_level": r.target_level,
                "ad_code": r.ad_code,
                "country_name": r.country_name,
                "province_name": r.province_name,
                "city_name": r.city_name,
                "district_name": r.district_name,
                "street_name": r.street_name,
                "full_path": r.full_path,
                "search_keywords": r.search_keywords,
                "iso2_code": r.iso2_code,
                "iso3_code": r.iso3_code,
                "postal_code": r.postal_code,
                "source_type": r.source_type,
                "admin_type": r.admin_type,
            }
            for r in rows
        ]

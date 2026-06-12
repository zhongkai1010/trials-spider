"""region_standard_flat -- Repository

迁移自 ``apps/region/database/region_standard_flat.py``

"""

import json
import logging
from typing import Any, Optional

from sqlalchemy import select, update

from database.models import RegionStandardFlat
from database.repositories.base import BaseRepository

COUNTRY_NAME_CHINA = "中国"
TARGET_LEVEL_PROVINCE = "province"
TARGET_LEVEL_CITY = "city"
TARGET_LEVEL_DISTRICT = "district"
TARGET_LEVEL_STREET = "street"


def _path_key(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """提取 region_standard_flat 唯一路径键。"""
    return (
        str(row.get("country_name") or ""),
        str(row.get("province_name") or ""),
        str(row.get("city_name") or ""),
        str(row.get("district_name") or ""),
        str(row.get("street_name") or ""),
    )


class RegionStandardFlatRepository(BaseRepository[RegionStandardFlat]):
    model = RegionStandardFlat

    @staticmethod
    def _row_to_model_data(row: dict[str, Any]) -> dict[str, Any]:
        """将统一行转换为 ORM 字段字典。"""
        search_keywords = row.get("search_keywords") or []
        if isinstance(search_keywords, str):
            search_keywords_json = search_keywords
        else:
            search_keywords_json = json.dumps(search_keywords, ensure_ascii=False)
        return {
            "target_name": row.get("target_name") or "",
            "target_level": row.get("target_level") or "",
            "ad_code": row.get("ad_code") or "",
            "country_name": row.get("country_name") or "",
            "province_name": row.get("province_name") or "",
            "city_name": row.get("city_name") or "",
            "district_name": row.get("district_name") or "",
            "street_name": row.get("street_name") or "",
            "full_path": row.get("full_path") or "",
            "search_keywords": search_keywords_json,
            "iso2_code": row.get("iso2_code") or "",
            "iso3_code": row.get("iso3_code") or "",
            "postal_code": row.get("postal_code") or "",
            "source_type": row.get("source_type") or "",
            "admin_type": row.get("admin_type") or "",
        }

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

        self.session.add(self.model(**self._row_to_model_data(row)))
        self._finalize(commit=True)
        return "inserted"

    def upsert_many_skip_existing(
        self,
        rows: list[dict[str, Any]],
        logger: Optional[logging.Logger] = None,
        *,
        commit: bool = True,
    ) -> tuple[int, int]:
        """批量插入不存在的标准区域行，已存在路径保持跳过。"""
        if not rows:
            return 0, 0
        candidate_rows = []
        for row in rows:
            target_level = (row.get("target_level") or "").strip()
            target_name = (row.get("target_name") or "").strip()
            if not target_level or not target_name:
                if logger:
                    logger.debug("  跳过写入: 缺少 target_level/target_name => {}", row)
                continue
            candidate_rows.append(row)
        existing_keys = self._load_existing_path_keys(candidate_rows)
        inserted = 0
        skipped = len(rows) - len(candidate_rows)
        for row in candidate_rows:
            key = _path_key(row)
            if key in existing_keys:
                skipped += 1
                continue
            self.session.add(self.model(**self._row_to_model_data(row)))
            existing_keys.add(key)
            inserted += 1
        self._finalize(commit=commit)
        return inserted, skipped

    def _load_existing_path_keys(self, rows: list[dict[str, Any]]) -> set[tuple[str, str, str, str, str]]:
        """批量加载已存在的唯一路径键。"""
        wanted_keys = {_path_key(row) for row in rows}
        if not wanted_keys:
            return set()
        all_rows = self.session.query(
            self.model.country_name,
            self.model.province_name,
            self.model.city_name,
            self.model.district_name,
            self.model.street_name,
        ).all()
        return {
            (
                str(country_name or ""),
                str(province_name or ""),
                str(city_name or ""),
                str(district_name or ""),
                str(street_name or ""),
            )
            for country_name, province_name, city_name, district_name, street_name in all_rows
            if (
                str(country_name or ""),
                str(province_name or ""),
                str(city_name or ""),
                str(district_name or ""),
                str(street_name or ""),
            )
            in wanted_keys
        }

    def get_target_level_path_id_map(self) -> dict[tuple[str, str, str, str, str, str], int]:
        """一次性加载 ``target_level + 路径`` 到 id 的映射。"""
        rows = self.session.query(
            self.model.id,
            self.model.target_level,
            self.model.country_name,
            self.model.province_name,
            self.model.city_name,
            self.model.district_name,
            self.model.street_name,
        ).all()
        return {
            (
                str(target_level or ""),
                str(country_name or ""),
                str(province_name or ""),
                str(city_name or ""),
                str(district_name or ""),
                str(street_name or ""),
            ): int(row_id)
            for row_id, target_level, country_name, province_name, city_name, district_name, street_name in rows
        }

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

    def update_code_and_type_many(self, updates: list[dict[str, Any]], *, commit: bool = True) -> int:
        """批量更新行政区划编码和管理类型。"""
        updated = 0
        for item in updates:
            row_id = int(item.get("row_id") or 0)
            if row_id <= 0:
                continue
            self.session.execute(
                update(self.model)
                .where(self.model.id == row_id)
                .values(
                    ad_code=item.get("ad_code") or "",
                    admin_type=item.get("admin_type") or "",
                )
            )
            updated += 1
        if updated > 0:
            self._finalize(commit=commit)
        return updated

    def update_postal_code(self, *, row_id: int, postal_code: str) -> None:
        """TBD."""
        if not postal_code:
            return
        inst = self.session.get(self.model, row_id)
        if inst:
            setattr(inst, "postal_code", postal_code)
            self._finalize(commit=True)

    def update_postal_code_many(self, updates: list[dict[str, Any]], *, commit: bool = True) -> int:
        """批量更新邮编。"""
        updated = 0
        for item in updates:
            row_id = int(item.get("row_id") or 0)
            postal_code = str(item.get("postal_code") or "").strip()
            if row_id <= 0 or not postal_code:
                continue
            self.session.execute(
                update(self.model)
                .where(self.model.id == row_id)
                .values(postal_code=postal_code)
            )
            updated += 1
        if updated > 0:
            self._finalize(commit=commit)
        return updated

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

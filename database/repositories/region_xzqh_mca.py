"""region_xzqh_mca -- Repository

迁移自 ``apps/region/database/region_xzqh_mca.py``

"""

from typing import Any, Optional

from database.models import RegionXzqhMca
from database.repositories.base import BaseRepository


class RegionXzqhMcaRepository(BaseRepository[RegionXzqhMca]):
    model = RegionXzqhMca

    def list_by_province(self, province: str) -> list[RegionXzqhMca]:
        """按省份查询行政区划列表。"""
        return self.list_by(province=province, limit=-1)

    def get_by_admin_division_code(self, code: str) -> Optional[RegionXzqhMca]:
        """按行政区划代码查询单条记录。"""
        return self.get_or_none(admin_division_code=code)

    def insert_many(self, rows: list[dict[str, Any]], batch_size: int = 500) -> int:
        """批量插入，5 元组唯一键已存在则跳过，分批提交，单批失败逐条回退。

        预加载已有唯一键集合到内存，避免逐条 get_or_none 查询。

        Args:
            rows: 字典列表
            batch_size: 每批提交条数，默认 500

        Returns:
            实际插入条数
        """
        if not rows:
            return 0

        # region 预加载已有唯一键集合（province, prefecture, county, seat, admin_level）
        existing_keys: set[tuple[str, str, str, str, str]] = {
            (str(r[0] or ""), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), str(r[4] or ""))
            for r in self.session.query(
                self.model.province,
                self.model.prefecture,
                self.model.county,
                self.model.seat,
                self.model.admin_level,
            ).all()
        }
        # endregion

        # region 内部分批处理函数（不单独 commit）
        def _process_batch(batch: list[dict[str, Any]]) -> int:
            ins = 0
            for r in batch:
                key = (
                    str(r.get("province") or ""),
                    str(r.get("prefecture") or ""),
                    str(r.get("county") or ""),
                    str(r.get("seat") or ""),
                    str(r.get("admin_level") or ""),
                )
                if key in existing_keys:
                    continue
                existing_keys.add(key)
                self.session.add(
                    self.model(
                        province=key[0],
                        prefecture=key[1],
                        county=key[2],
                        seat=key[3],
                        admin_level=key[4],
                        type=str(r.get("type") or ""),
                        population=str(r.get("population") or ""),
                        area=str(r.get("area") or ""),
                        area_code=str(r.get("area_code") or ""),
                        postal_code=str(r.get("postal_code") or ""),
                        admin_division_code=str(r.get("admin_division_code") or ""),
                    )
                )
                ins += 1
            return ins

        # endregion

        total_ins = 0
        # region 分批提交，单批失败逐条回退
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            try:
                ins = _process_batch(batch)
                self._finalize(commit=True)
                total_ins += ins
            except Exception:
                for r in batch:
                    try:
                        ins = _process_batch([r])
                        self._finalize(commit=True)
                        total_ins += ins
                    except Exception:
                        pass
        # endregion
        return total_ins

    def get_distinct_provinces(self) -> list[dict[str, Any]]:
        """查询 region_xzqh_mca 表中所有不重复的省份名称。

        Returns:
            字典列表，每项含 province 字段。
        """
        from sqlalchemy import distinct

        rows = self.session.query(distinct(self.model.province)).filter(self.model.province != "").all()
        return [{"province": r[0]} for r in rows if r[0]]

    def get_distinct_prefectures_by_province(self, province_raw: str) -> list[dict[str, Any]]:
        """按省份查询不重复的地级市列表。"""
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

    def get_distinct_counties_by_province_prefecture(self, province_raw: str, prefecture_raw: str) -> list[dict[str, Any]]:
        """按省份+地市查询 region_xzqh_mca 表中所有不重复的区县名称。

        Args:
            province_raw: 省份名称（精确匹配）。
            prefecture_raw: 地市名称（精确匹配）。

        Returns:
            字典列表，每项含 county 字段。
        """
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
        """按省份前缀匹配 + 地市精确匹配反查邮编。

        Args:
            province_raw: 省份名称（支持 LIKE 前缀匹配）。
            prefecture_raw: 地市名称（精确匹配）。

        Returns:
            匹配到的邮编字符串；无匹配时返回空字符串。
        """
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
        """按省份前缀匹配 + 地市精确匹配 + 区县精确匹配反查邮编。

        Args:
            province_raw: 省份名称（支持 LIKE 前缀匹配）。
            prefecture_raw: 地市名称（精确匹配）。
            county_raw: 区县名称（精确匹配）。

        Returns:
            匹配到的邮编字符串；无匹配时返回空字符串。
        """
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

    def build_postal_code_map(self) -> tuple[dict[str, dict[str, str]], dict[tuple[str, str, str], str]]:
        """一次性预加载 xzqh 邮编映射，供批量反查使用。

        一次查询加载全部带邮编的记录，构建两级映射：
        - city 级：``{province_raw: {prefecture_raw: postal_code}}``
        - district 级：``{(province_raw, prefecture_raw, county_raw): postal_code}``

        Returns:
            ``(city_postal_map, district_postal_map)``，反查时需对 province_raw
            做 LIKE 前缀匹配，保持与 get_postal_code_for_city/district 语义一致。
        """
        rows = (
            self.session.query(
                self.model.province,
                self.model.prefecture,
                self.model.county,
                self.model.postal_code,
            )
            .filter(self.model.postal_code != "")
            .all()
        )
        city_postal_map: dict[str, dict[str, str]] = {}
        district_postal_map: dict[tuple[str, str, str], str] = {}
        for province, prefecture, county, postal_code in rows:
            province_raw = str(province or "")
            prefecture_raw = str(prefecture or "")
            county_raw = str(county or "")
            postal = str(postal_code or "").strip()
            if not postal:
                continue
            # 城市级映射：以地市为主键，省份归组（同地市取首次出现邮编）
            city_postal_map.setdefault(province_raw, {})
            if prefecture_raw and prefecture_raw not in city_postal_map[province_raw]:
                city_postal_map[province_raw][prefecture_raw] = postal
            # 区县级映射：(province, prefecture, county) -> postal_code
            if prefecture_raw and county_raw:
                key = (province_raw, prefecture_raw, county_raw)
                if key not in district_postal_map:
                    district_postal_map[key] = postal
        return city_postal_map, district_postal_map

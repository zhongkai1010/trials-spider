"""region_country_code -- Repository

国家代码表按 name_zh 唯一 upsert

迁移自 ``apps/region/database/region_country_code.py``

"""

from typing import Any, Optional

from sqlalchemy import func, or_

from database.models import RegionCountryCode
from database.repositories.base import BaseRepository


class RegionCountryCodeRepository(BaseRepository[RegionCountryCode]):
    model = RegionCountryCode

    def get_by_iso2(self, iso2: str) -> Optional[RegionCountryCode]:
        """按 ISO2 代码查询国家记录。"""
        return self.get_or_none(iso2=iso2)

    def get_by_iso3(self, iso3: str) -> Optional[RegionCountryCode]:
        """按 ISO3 代码查询国家记录。"""
        return self.get_or_none(iso3=iso3)

    def get_by_numeric_code(self, code: str) -> Optional[RegionCountryCode]:
        """按数字代码查询国家记录。"""
        return self.get_or_none(numeric_code=code)

    def get_by_name_zh(self, name_zh: str) -> Optional[RegionCountryCode]:
        """按中文名称查询国家记录。"""
        return self.get_or_none(name_zh=name_zh)

    def upsert_many(self, rows: list[dict[str, Any]], batch_size: int = 500) -> tuple[int, int]:
        """按中文简称（name_zh）唯一 upsert，分批提交，单批失败逐条回退。

        预加载已有 name_zh 集合到内存，避免逐条 get_or_none 查询；
        按 batch_size 分批提交，单批异常时退化到逐条写入。

        Args:
            rows: 字典列表
            batch_size: 每批提交条数，默认 500

        Returns:
            (新增条数, 更新条数)
        """
        if not rows:
            return 0, 0

        # region 预加载已有 name_zh 集合，避免逐条 get_or_none
        existing_names: set[str] = {r[0] for r in self.session.query(self.model.name_zh).all()}
        # endregion

        _update_fields = (
            "name_en",
            "iso2",
            "iso3",
            "numeric_code",
            "phone_code",
            "domain_suffix",
            "remark",
            "icon",
        )

        # region 内部分批处理函数（不单独 commit）
        def _process_batch(batch: list[dict[str, Any]]) -> tuple[int, int]:
            ins, upd = 0, 0
            for r in batch:
                name_zh = (r.get("name_zh") or "").strip()
                if not name_zh:
                    continue
                if name_zh in existing_names:
                    existing = self.get_or_none(name_zh=name_zh)
                    if existing is not None:
                        for field in _update_fields:
                            if field in r:
                                new_value = r[field] or ""
                                if field == "icon" and new_value != (existing.icon or ""):
                                    existing.icon_base64 = ""
                                setattr(existing, field, new_value)
                        upd += 1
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
                    existing_names.add(name_zh)
                    ins += 1
            return ins, upd

        # endregion

        total_ins, total_upd = 0, 0
        # region 分批提交，单批失败逐条回退
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            try:
                ins, upd = _process_batch(batch)
                self._finalize(commit=True)
                total_ins += ins
                total_upd += upd
            except Exception:
                for r in batch:
                    try:
                        ins, upd = _process_batch([r])
                        self._finalize(commit=True)
                        total_ins += ins
                        total_upd += upd
                    except Exception:
                        pass
        # endregion
        return total_ins, total_upd

    def count_all(self) -> int:
        """返回 region_country_code 表中所有记录的总数。

        Returns:
            记录总数。
        """
        return super().count_all()

    def get_basic_rows(self) -> list[dict[str, Any]]:
        """查询 region_country_code 所有行，仅返回归类所需的基础字段。

        Returns:
            字典列表，每项含 name_zh、name_en、iso2、iso3、numeric_code、
            phone_code、domain_suffix。
        """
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

    def get_rows_needing_icon_download(self) -> list[RegionCountryCode]:
        """查询 icon 有值但 icon_base64 为空的记录。

        Returns:
            RegionCountryCode 列表。
        """
        return (
            self.session.query(self.model)
            .filter(self.model.icon.isnot(None))
            .filter(func.trim(self.model.icon) != "")
            .filter(
                or_(
                    self.model.icon_base64.is_(None),
                    func.trim(self.model.icon_base64) == "",
                )
            )
            .all()
        )

    def update_icon_base64_by_id(self, record_id: int, icon_base64: str) -> bool:
        """按主键更新 icon_base64 字段。

        Args:
            record_id: 记录主键。
            icon_base64: icon 的 base64 字符串。

        Returns:
            是否更新成功。
        """
        record = self.get_or_none(id=record_id)
        if record is None:
            return False
        record.icon_base64 = icon_base64
        self._finalize(commit=True)
        return True

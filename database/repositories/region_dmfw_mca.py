"""region_dmfw_mca -- Repository

迁移自 ``apps/region/database/region_dmfw_mca.py``

"""

from typing import Any, Optional

from database.models import RegionDmfwMca
from database.repositories.base import BaseRepository


class RegionDmfwMcaRepository(BaseRepository[RegionDmfwMca]):
    model = RegionDmfwMca

    def get_by_code(self, code: str) -> Optional[RegionDmfwMca]:
        """按区划代码查询单条记录。"""
        return self.get_or_none(code=code)

    def list_by_level(self, level: str, limit: int = -1) -> list[RegionDmfwMca]:
        """按行政级别查询记录列表。"""
        return self.list_by(level=level, limit=limit if limit > 0 else 10000)

    def get_rows_by_level(self, level: int) -> list[dict[str, Any]]:
        """按行政级别查询行数据列表。"""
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

    def insert_many(self, rows: list[dict[str, Any]], batch_size: int = 500) -> int:
        """批量插入，code 已存在则跳过，分批提交，单批失败逐条回退。

        预加载已有 code 集合到内存，避免逐条 get_or_none 查询。

        Args:
            rows: 字典列表
            batch_size: 每批提交条数，默认 500

        Returns:
            实际插入条数
        """
        if not rows:
            return 0

        # region 预加载已有 code 集合，避免逐条 get_or_none
        existing_codes: set[str] = {r[0] for r in self.session.query(self.model.code).all()}
        # endregion

        # region 内部分批处理函数（不单独 commit）
        def _process_batch(batch: list[dict[str, Any]]) -> int:
            ins = 0
            for r in batch:
                code = str(r.get("code") or "").strip()
                if not code or code in existing_codes:
                    continue
                existing_codes.add(code)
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

    def upsert_many(self, rows: list[dict[str, Any]], batch_size: int = 500) -> tuple[int, int]:
        """按 code 唯一 upsert，分批提交，单批失败逐条回退。

        预加载已有 code 集合到内存，避免逐条 get_or_none 查询。

        Args:
            rows: 字典列表
            batch_size: 每批提交条数，默认 500

        Returns:
            (新增条数, 更新条数)
        """
        if not rows:
            return 0, 0

        # region 预加载已有 code 集合，避免逐条 get_or_none
        existing_codes: set[str] = {r[0] for r in self.session.query(self.model.code).all()}
        # endregion

        _update_fields = ("level", "type", "province", "city", "district", "street")

        # region 内部分批处理函数（不单独 commit）
        def _process_batch(batch: list[dict[str, Any]]) -> tuple[int, int]:
            ins, upd = 0, 0
            for r in batch:
                code = str(r.get("code") or "").strip()
                if not code:
                    continue
                if code in existing_codes:
                    existing = self.get_or_none(code=code)
                    if existing is not None:
                        for field in _update_fields:
                            if field in r:
                                setattr(existing, field, str(r[field] or ""))
                        upd += 1
                else:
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
                    existing_codes.add(code)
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

    def get_all_rows(self) -> list[dict[str, Any]]:
        """获取所有记录."""
        rows = self.session.query(self.model).all()
        return [
            {
                "code": r.code,
                "level": r.level,
                "type": r.type,
                "province": r.province,
                "city": r.city,
                "district": r.district,
                "street": r.street,
            }
            for r in rows
        ]

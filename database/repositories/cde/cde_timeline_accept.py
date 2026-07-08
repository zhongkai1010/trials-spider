"""cde_timeline_accept -- Repository

受理号时间线表查询、清空与批量写入。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, insert

from common.log import Logger
from database.models import CDETimelineAccept
from database.repositories.base import BaseRepository


class CDETimelineAcceptRepository(BaseRepository[CDETimelineAccept]):
    """受理号时间线表 Repository."""

    model = CDETimelineAccept

    def get_all_id_bounds(self) -> tuple[int, int] | None:
        """获取全部记录的最小和最大 id."""
        min_id, max_id = self.session.query(func.min(self.model.id), func.max(self.model.id)).one()
        if min_id is None or max_id is None:
            return None
        return int(min_id), int(max_id)

    def count_all_id_range(self, min_id: int, max_id: int) -> int:
        """统计指定 id 区间内的真实记录数."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
            )
            .count()
        )

    def fetch_entities_id_window(
        self,
        *,
        min_id: int,
        max_id: int,
        after_id: int,
        limit: int,
    ) -> list[CDETimelineAccept]:
        """按 id keyset 窗口读取 ORM 记录."""
        return (
            self.session.query(self.model)
            .filter(
                self.model.id >= min_id,
                self.model.id <= max_id,
                self.model.id > after_id,
            )
            .order_by(self.model.id)
            .limit(limit)
            .all()
        )

    def delete_all(self) -> int:
        """清空受理号时间线表。

        Returns:
            删除行数。
        """
        deleted = self.session.query(self.model).delete()
        self._finalize(commit=True)
        return deleted or 0

    def batch_insert_records(
        self,
        records: list[dict[str, Any]],
        *,
        batch_size: int = 1000,
        logger: Logger | None = None,
    ) -> tuple[int, int]:
        """分批插入时间线记录；单批失败时逐条回退，避免整批丢失。

        Args:
            records: 待写入字段 dict 列表。
            batch_size: 每批提交条数。
            logger: 可选日志对象，用于记录失败批次与单条。

        Returns:
            ``(成功条数, 失败条数)``。
        """
        if not records:
            return 0, 0

        written = 0
        failed = 0
        for start in range(0, len(records), batch_size):
            batch = records[start : start + batch_size]
            try:
                self.session.execute(insert(self.model), batch)
                self._finalize(commit=True)
                written += len(batch)
            except Exception:
                self.session.rollback()
                if logger is not None:
                    logger.warning(
                        "  批次 [{}:{}] 写入失败，回退逐条重试",
                        start,
                        start + len(batch),
                    )
                for record in batch:
                    try:
                        self.session.execute(insert(self.model), [record])
                        self._finalize(commit=True)
                        written += 1
                    except Exception:
                        self.session.rollback()
                        failed += 1
                        if logger is not None:
                            accept_id = record.get("accept_id") or record.get("acceptid_code") or "?"
                            logger.warning(
                                "  单条写入失败 accept_id={} event_type={}",
                                accept_id,
                                record.get("event_type"),
                            )
        return written, failed

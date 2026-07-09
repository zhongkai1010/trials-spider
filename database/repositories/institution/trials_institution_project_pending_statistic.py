"""trials_institution_project_pending_statistic -- Repository."""

from __future__ import annotations

from typing import Any

from database.models import TrialInstitutionProjectPendingStatistic
from database.repositories.base import BaseRepository
from database.repositories.statistic_row_insert import insert_statistic_rows_in_batches


class TrialInstitutionProjectPendingStatisticRepository(BaseRepository[TrialInstitutionProjectPendingStatistic]):
    """机构待处理项目名称统计表数据访问."""

    model = TrialInstitutionProjectPendingStatistic

    def clear_all(self) -> int:
        """清空全部统计结果.

        Returns:
            删除的统计记录数.
        """
        deleted = self.session.query(self.model).delete()
        self._finalize(commit=True)
        return deleted or 0

    def bulk_insert(self, rows: list[dict[str, Any]], *, batch_size: int = 1000) -> int:
        """批量插入统计结果.

        Args:
            rows: 待写入的统计行.
            batch_size: 每批写入条数.

        Returns:
            成功插入条数.
        """
        inserted, _ = self._insert_rows_in_batches(rows, commit=True, batch_size=batch_size)
        return inserted

    def replace_all(self, rows: list[dict[str, Any]], *, batch_size: int = 1000) -> tuple[int, int]:
        """清空后全量写入统计结果.

        Args:
            rows: 待写入的统计行.
            batch_size: 每批写入条数.

        Returns:
            ``(成功条数, 失败条数)``.
        """
        self.clear_all()
        if not rows:
            return 0, 0
        return self._insert_rows_in_batches(rows, commit=True, batch_size=batch_size)

    def _insert_rows_in_batches(
        self,
        rows: list[dict[str, Any]],
        *,
        commit: bool,
        batch_size: int,
    ) -> tuple[int, int]:
        """分批写入统计结果，单批失败时逐条回退."""
        return insert_statistic_rows_in_batches(
            session=self.session,
            model=self.model,
            rows=rows,
            commit=commit,
            batch_size=batch_size,
            finalize=lambda: self._finalize(commit=commit),
        )

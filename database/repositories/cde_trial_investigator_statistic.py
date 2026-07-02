"""cde_trial_investigator_statistic -- Repository"""

from __future__ import annotations

from typing import Any

from sqlalchemy import inspect as sa_inspect

from database.models import CDETrialInvestigatorStatistic
from database.repositories.base import BaseRepository


class CDETrialInvestigatorStatisticRepository(BaseRepository):
    """研究者维度试验统计表数据访问。"""

    model = CDETrialInvestigatorStatistic

    def clear_all(self) -> None:
        """清空全部统计结果。"""
        self.session.query(self.model).delete()
        self._finalize(commit=True)

    def insert_rows(self, rows: list[dict[str, Any]], *, commit: bool = True, batch_size: int = 500) -> int:
        """批量插入统计结果。"""
        inserted, _ = self._insert_rows_in_batches(rows, commit=commit, batch_size=batch_size)
        return inserted

    def replace_all(self, rows: list[dict[str, Any]], *, batch_size: int = 500) -> tuple[int, int]:
        """清空后全量写入统计结果，返回 (成功条数, 失败条数)。"""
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
        """分批写入；单批失败时逐条回退。"""
        if not rows:
            return 0, 0

        inserted = 0
        errors = 0
        mapper = sa_inspect(self.model)
        for offset in range(0, len(rows), batch_size):
            chunk = rows[offset : offset + batch_size]
            try:
                self.session.bulk_insert_mappings(mapper, chunk)
                if commit:
                    self._finalize(commit=True)
                inserted += len(chunk)
            except Exception:
                self.session.rollback()
                for row in chunk:
                    try:
                        self.session.bulk_insert_mappings(mapper, [row])
                        if commit:
                            self._finalize(commit=True)
                        inserted += 1
                    except Exception:
                        self.session.rollback()
                        errors += 1
        return inserted, errors

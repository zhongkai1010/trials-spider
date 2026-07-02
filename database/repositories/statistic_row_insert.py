"""统计表批量写入辅助。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from database import BaseModel

M = TypeVar("M", bound=BaseModel)


class StatisticInsertError(Exception):
    """统计表批量写入存在失败行。"""

    def __init__(self, *, inserted: int, errors: int, cause: Exception | None = None) -> None:
        self.inserted = inserted
        self.errors = errors
        self.cause = cause
        super().__init__(f"统计写入失败: 成功 {inserted} 条, 失败 {errors} 条")


def insert_statistic_rows_in_batches(
    *,
    session: Session,
    model: type[M],
    rows: list[dict[str, Any]],
    commit: bool,
    batch_size: int,
    finalize: Callable[[], None],
) -> tuple[int, int]:
    """分批写入统计结果；单批失败时逐条回退。

    Args:
        session: SQLAlchemy 会话。
        model: 统计表 ORM 模型类。
        rows: 待写入的字典行列表。
        commit: 每批成功后是否提交。
        batch_size: 每批条数。
        finalize: 单批或单行成功后的提交/收尾回调（通常为 Repository._finalize）。

    Returns:
        ``(成功条数, 0)``。

    Raises:
        StatisticInsertError: 存在写入失败的行时抛出，由调用方记录日志。
    """
    if not rows:
        return 0, 0

    inserted = 0
    errors = 0
    first_exc: Exception | None = None
    mapper = sa_inspect(model)

    for offset in range(0, len(rows), batch_size):
        chunk = rows[offset : offset + batch_size]
        try:
            session.bulk_insert_mappings(mapper, chunk)
            if commit:
                finalize()
            inserted += len(chunk)
        except Exception as exc:
            session.rollback()
            if first_exc is None:
                first_exc = exc
            for row in chunk:
                try:
                    session.bulk_insert_mappings(mapper, [row])
                    if commit:
                        finalize()
                    inserted += 1
                except Exception as row_exc:
                    session.rollback()
                    errors += 1
                    if first_exc is None:
                        first_exc = row_exc

    if errors:
        raise StatisticInsertError(inserted=inserted, errors=errors, cause=first_exc)
    return inserted, 0

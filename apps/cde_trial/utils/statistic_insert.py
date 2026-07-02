"""CDE 实体维度统计写入辅助（Worker 层日志兜底）。"""

from __future__ import annotations

from typing import Any, Protocol

from database.repositories.statistic_row_insert import StatisticInsertError


class _StatisticReplaceRepo(Protocol):
    """支持全量替换写入的统计 Repository 协议。"""

    def replace_all(self, rows: list[dict[str, Any]], *, batch_size: int) -> tuple[int, int]: ...


def replace_statistic_rows(
    repo: _StatisticReplaceRepo,
    stats: list[dict[str, Any]],
    *,
    batch_size: int,
    logger: Any,
) -> tuple[int, int]:
    """全量写入统计结果；失败时由 Worker 记录日志。

    Args:
        repo: 统计表 Repository。
        stats: 待写入的统计行。
        batch_size: 批量写入条数。
        logger: Worker 日志记录器。

    Returns:
        ``(成功条数, 失败条数)``。
    """
    try:
        return repo.replace_all(stats, batch_size=batch_size)
    except StatisticInsertError as exc:
        logger.warning("  写入失败条数: {}", exc.errors)
        if exc.cause is not None:
            logger.error("  写入失败原因: {}", exc.cause)
        if stats and exc.errors >= len(stats):
            logger.error(
                "  全部写入失败，常见原因：spider-cde-trial.db 统计表结构与 ORM 不一致，"
                "请执行 scripts/init_databases.py 同步数据库结构"
            )
        return exc.inserted, exc.errors

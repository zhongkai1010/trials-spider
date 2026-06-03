"""为已有 SQLite 表补齐 ORM 模型中缺失的列.

``create_all`` 只建新表，不会改已有表结构；本模块在建表后按模型定义追加缺失列。
"""

from __future__ import annotations

import logging
import uuid
from typing import Sequence

from sqlalchemy import Table, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateColumn

logger = logging.getLogger(__name__)


def migrate_missing_columns(engine: Engine, tables: Sequence[Table]) -> None:
    """按 ORM 定义补齐已有表中缺失的列（幂等）。"""
    inspector = inspect(engine)
    added_total = 0

    with engine.begin() as conn:
        for table in tables:
            if not inspector.has_table(table.name):
                continue

            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue

                col = column.copy()
                col.nullable = True
                fragment = str(CreateColumn(col).compile(dialect=engine.dialect))
                ddl = f'ALTER TABLE "{table.name}" ADD {fragment}'
                logger.info("  补齐列: %s", ddl)
                conn.execute(text(ddl))
                added_total += 1

                if column.name == "sync_guid":
                    rows = conn.execute(
                        text(f'SELECT rowid FROM "{table.name}" WHERE "sync_guid" IS NULL')
                    )
                    for (rowid,) in rows:
                        conn.execute(
                            text(
                                f'UPDATE "{table.name}" SET "sync_guid" = :guid WHERE rowid = :rowid'
                            ),
                            {"guid": str(uuid.uuid4()), "rowid": rowid},
                        )

                if column.unique:
                    idx = f"uq_{table.name}_{column.name}"
                    conn.execute(
                        text(
                            f'CREATE UNIQUE INDEX IF NOT EXISTS "{idx}" '
                            f'ON "{table.name}" ("{column.name}")'
                        )
                    )
                    logger.info("  创建唯一索引: %s", idx)

    if added_total:
        logger.info("  已补齐 %d 个缺失列", added_total)

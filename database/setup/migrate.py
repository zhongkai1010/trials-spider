"""为已有 SQLite 表补齐 ORM 模型中缺失的列.

``create_all`` 只建新表，不会改已有表结构；本模块在建表后按模型定义追加缺失列。
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Sequence

from sqlalchemy import Table, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.schema import CreateColumn, CreateIndex

logger = logging.getLogger(__name__)

_CFDI_TABLE_RENAMES: dict[str, str] = {
    "cfdi_institutions": "cfdi_institution",
    "cfdi_investigators": "cfdi_investigator",
    "cfdi_inspections": "cfdi_inspection",
    "cfdi_institution_changes": "cfdi_institution_change",
}

_CFDI_OBSOLETE_INDEXES: tuple[str, ...] = (
    "idx_cfdi_institutions_institution_name",
    "idx_cfdi_institutions_is_parsed",
    "idx_cfdi_institutions_province",
    "idx_cfdi_investigators_principal_investigator",
    "idx_cfdi_investigators_registration_number",
    "idx_cfdi_inspections_inspection_date",
    "idx_cfdi_inspections_registration_number",
    "idx_cfdi_institution_changes_registration_number",
    "idx_cfdi_institution_changes_source_time",
    "idx_cfdi_institution_changes_unique",
)


def migrate_cfdi_legacy_schema(engine: Engine) -> None:
    """将旧库复数表名迁移为 ORM 单数表名，并清理遗留索引名（幂等）。"""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "cfdi_inspection" in tables and "cfdi_inspections" in tables:
            empty = conn.execute(text("SELECT COUNT(*) FROM cfdi_inspection")).scalar() == 0
            if empty:
                conn.execute(text('DROP TABLE "cfdi_inspection"'))
                tables.discard("cfdi_inspection")
                logger.info("  删除空表 cfdi_inspection（保留 cfdi_inspections 待重命名）")

        for old_name, new_name in _CFDI_TABLE_RENAMES.items():
            if old_name not in tables or new_name in tables:
                continue
            conn.execute(text(f'ALTER TABLE "{old_name}" RENAME TO "{new_name}"'))
            tables.discard(old_name)
            tables.add(new_name)
            logger.info("  重命名表: %s -> %s", old_name, new_name)

        for index_name in _CFDI_OBSOLETE_INDEXES:
            conn.execute(text(f'DROP INDEX IF EXISTS "{index_name}"'))
            logger.info("  删除遗留索引: %s", index_name)


def _expected_index_names(table: Table) -> set[str]:
    """ORM 表期望保留的索引名（含 unique 列对应的 uq_ 索引）。"""
    names = {idx.name for idx in table.indexes}
    for column in table.columns:
        if column.unique and column.name != "id":
            names.add(f"uq_{table.name}_{column.name}")
    return names


def _execute_ddl_with_retry(engine: Engine, ddl: str, *, label: str) -> None:
    """执行 DDL，遇 SQLite locked 时指数退避重试。"""
    for attempt in range(6):
        try:
            with engine.begin() as conn:
                conn.execute(text(ddl))
            return
        except OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt >= 5:
                raise
            delay = 0.5 * (2**attempt)
            logger.warning("  DDL 遇锁重试 (%s)，%0.1fs 后第 %d 次: %s", label, delay, attempt + 2, ddl)
            time.sleep(delay)


def migrate_drop_obsolete_indexes(engine: Engine, tables: Sequence[Table]) -> None:
    """删除 ORM 表上不在模型定义中的遗留索引（幂等）。"""
    table_by_name = {table.name: table for table in tables}
    dropped_total = 0

    with engine.connect() as conn:
        rows = list(
            conn.execute(
                text("SELECT name, tbl_name FROM sqlite_master WHERE type='index'"),
            ).fetchall()
        )
    for index_name, tbl_name in rows:
        if index_name.startswith("sqlite_autoindex"):
            continue
        table = table_by_name.get(tbl_name)
        if table is None:
            continue
        if index_name in _expected_index_names(table):
            continue
        _execute_ddl_with_retry(
            engine,
            f'DROP INDEX IF EXISTS "{index_name}"',
            label=f"{index_name}@{tbl_name}",
        )
        logger.info("  删除遗留索引: %s (表 %s)", index_name, tbl_name)
        dropped_total += 1

    if dropped_total:
        logger.info("  已删除 %d 个遗留索引", dropped_total)


_TRIALS_SPIDER_TABLE_RENAMES: dict[str, str] = {
    "trials_institution_names": "trials_institution_name",
    "trials_investigator_names": "trials_investigator_name",
    "trials_standard_institutions": "trials_standard_institution",
    "trials_standard_investigators": "trials_standard_investigator",
}

_TRIALS_SPIDER_DROP_TABLES: tuple[str, ...] = (
    "trials_standard_institutions_copy1",
)


def migrate_trials_spider_legacy_schema(engine: Engine) -> None:
    """将 trials-spider 旧库复数表名迁移为 ORM 单数表名，并清理历史副本表（幂等）。"""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table_name in _TRIALS_SPIDER_DROP_TABLES:
            if table_name not in tables:
                continue
            conn.execute(text(f'DROP TABLE "{table_name}"'))
            tables.discard(table_name)
            logger.info("  删除历史表: %s", table_name)

        for old_name, new_name in _TRIALS_SPIDER_TABLE_RENAMES.items():
            if old_name not in tables or new_name in tables:
                continue
            conn.execute(text(f'ALTER TABLE "{old_name}" RENAME TO "{new_name}"'))
            tables.discard(old_name)
            tables.add(new_name)
            logger.info("  重命名表: %s -> %s", old_name, new_name)


def create_missing_tables(engine: Engine, tables: Sequence[Table]) -> None:
    """仅创建尚不存在的 ORM 表（含模型定义的索引）。

    不使用 ``metadata.create_all``，避免在已有表上重复执行索引 DDL 并与
    旧库遗留的同名索引冲突。
    """
    inspector = inspect(engine)
    created_total = 0

    for table in tables:
        if inspector.has_table(table.name):
            continue
        table.create(bind=engine, checkfirst=True)
        logger.info("  创建表: %s", table.name)
        created_total += 1

    if created_total:
        logger.info("  已创建 %d 张新表", created_total)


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
                # SQLite ALTER ADD 不支持 CURRENT_TIMESTAMP 等非常量默认值
                col.server_default = None
                col.default = None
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

                if column.name in ("created_at", "updated_at"):
                    conn.execute(
                        text(
                            f'UPDATE "{table.name}" SET "{column.name}" = CURRENT_TIMESTAMP '
                            f'WHERE "{column.name}" IS NULL'
                        )
                    )

                if column.name == "is_deleted":
                    conn.execute(
                        text(f'UPDATE "{table.name}" SET "is_deleted" = 0 WHERE "is_deleted" IS NULL')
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


def migrate_missing_indexes(engine: Engine, tables: Sequence[Table]) -> None:
    """按 ORM 定义补齐已有表上缺失的索引（幂等，SQLite 使用 IF NOT EXISTS）。"""
    inspector = inspect(engine)
    added_total = 0

    with engine.begin() as conn:
        existing = {
            row[0]
            for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='index'"))
        }
        for table in tables:
            if not inspector.has_table(table.name):
                continue
            for index in table.indexes:
                if index.name in existing:
                    continue
                ddl = str(CreateIndex(index).compile(dialect=engine.dialect))
                if "IF NOT EXISTS" not in ddl.upper():
                    if ddl.upper().startswith("CREATE UNIQUE INDEX"):
                        ddl = ddl.replace("CREATE UNIQUE INDEX", "CREATE UNIQUE INDEX IF NOT EXISTS", 1)
                    else:
                        ddl = ddl.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS", 1)
                logger.info("  补齐索引: %s", ddl)
                conn.execute(text(ddl))
                existing.add(index.name)
                added_total += 1

            for column in table.columns:
                if not column.unique or column.name == "id":
                    continue
                idx_name = f"uq_{table.name}_{column.name}"
                if idx_name in existing:
                    continue
                ddl = (
                    f'CREATE UNIQUE INDEX IF NOT EXISTS "{idx_name}" '
                    f'ON "{table.name}" ("{column.name}")'
                )
                logger.info("  补齐唯一索引: %s", ddl)
                conn.execute(text(ddl))
                existing.add(idx_name)
                added_total += 1

    if added_total:
        logger.info("  已补齐 %d 个缺失索引", added_total)


def migrate_all_tables_missing_is_deleted(engine: Engine) -> None:
    """为库内所有业务表补齐 ``is_deleted`` 列（幂等）。"""
    inspector = inspect(engine)
    added_total = 0

    with engine.begin() as conn:
        for table_name in inspector.get_table_names():
            if table_name.startswith("sqlite_"):
                continue

            existing = {c["name"] for c in inspector.get_columns(table_name)}
            if "is_deleted" in existing:
                continue

            ddl = f'ALTER TABLE "{table_name}" ADD COLUMN "is_deleted" INTEGER NOT NULL DEFAULT 0'
            logger.info("  补齐 is_deleted: %s", ddl)
            conn.execute(text(ddl))
            added_total += 1

    if added_total:
        logger.info("  已为 %d 张表补齐 is_deleted", added_total)

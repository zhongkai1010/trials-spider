"""按 ORM 模型创建缺失表/列/索引，并校验库结构差异."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from loguru import logger
from sqlalchemy import Index, Table, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateColumn


class SchemaMismatchError(RuntimeError):
    """数据库结构与 ORM 模型不一致。"""


@dataclass(frozen=True)
class TableSchemaDiff:
    """单张表与 ORM 模型的结构差异。"""

    table_name: str
    missing_columns: tuple[str, ...]
    extra_columns: tuple[str, ...]
    missing_indexes: tuple[str, ...]
    extra_indexes: tuple[str, ...]

    @property
    def columns_ok(self) -> bool:
        """字段是否与模型一致。"""
        return not self.missing_columns and not self.extra_columns

    @property
    def indexes_ok(self) -> bool:
        """索引是否与模型一致。"""
        return not self.missing_indexes and not self.extra_indexes


def analyze_schema_diff(engine: Engine, tables: Sequence[Table]) -> list[TableSchemaDiff]:
    """逐表对比 ORM 与 SQLite 实际结构，返回差异列表。"""
    inspector = inspect(engine)
    diffs: list[TableSchemaDiff] = []

    for table in tables:
        if not inspector.has_table(table.name):
            diffs.append(
                TableSchemaDiff(
                    table_name=table.name,
                    missing_columns=tuple(col.name for col in table.columns),
                    extra_columns=(),
                    missing_indexes=tuple(sorted(_expected_index_names(table))),
                    extra_indexes=(),
                )
            )
            continue

        model_cols = {col.name for col in table.columns}
        db_cols = {col["name"] for col in inspector.get_columns(table.name)}
        expected_indexes = _expected_index_names(table)
        actual_indexes = _actual_index_names(engine, table.name)

        diffs.append(
            TableSchemaDiff(
                table_name=table.name,
                missing_columns=tuple(sorted(model_cols - db_cols)),
                extra_columns=tuple(sorted(db_cols - model_cols)),
                missing_indexes=tuple(sorted(expected_indexes - actual_indexes)),
                extra_indexes=tuple(sorted(actual_indexes - expected_indexes)),
            )
        )

    return diffs


def _column_unique_index_name(table: Table, column_name: str) -> str:
    """列级 ``unique=True`` 对应的命名唯一索引（与校验口径一致）。"""
    return f"uq_{table.name}_{column_name}"


def _iter_column_unique_indexes(table: Table) -> list[tuple[str, object]]:
    """返回列级唯一约束对应的 ``(索引名, Column)``（跳过 id 与已在 __table_args__ 声明的索引）。"""
    explicit_names = {idx.name for idx in table.indexes}
    pairs: list[tuple[str, object]] = []
    for column in table.columns:
        if not column.unique or column.name == "id":
            continue
        name = _column_unique_index_name(table, column.name)
        if name in explicit_names:
            continue
        pairs.append((name, column))
    return pairs


def _expected_index_names(table: Table) -> set[str]:
    """ORM 表期望的索引名（含 unique 列对应的 uq_ 索引）。"""
    names = {str(idx.name) for idx in table.indexes if idx.name}
    for idx_name, _ in _iter_column_unique_indexes(table):
        names.add(idx_name)
    return names


def _actual_index_names(engine: Engine, table_name: str) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name = :tbl"),
            {"tbl": table_name},
        ).fetchall()
    return {str(name) for (name,) in rows if name and not str(name).startswith("sqlite_autoindex")}


def create_missing_tables(engine: Engine, tables: Sequence[Table]) -> None:
    """仅创建尚不存在的 ORM 表（含模型定义的索引）。"""
    inspector = inspect(engine)
    for table in tables:
        if inspector.has_table(table.name):
            continue
        table.create(bind=engine, checkfirst=True)
        logger.debug("  创建表: {}", table.name)


def create_missing_columns(engine: Engine, tables: Sequence[Table]) -> list[str]:
    """为已存在的表补齐 ORM 定义但库中缺失的列（SQLite ``ALTER TABLE ADD COLUMN``）。

    Returns:
        已添加列的 ``表名.列名`` 列表。
    """
    inspector = inspect(engine)
    applied: list[str] = []

    for table in tables:
        if not inspector.has_table(table.name):
            continue
        db_cols = {col["name"] for col in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in db_cols:
                continue
            col_ddl = str(CreateColumn(column).compile(dialect=engine.dialect))
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {col_ddl}'))
            applied.append(f"{table.name}.{column.name}")
            logger.debug("  添加列: {}.{}", table.name, column.name)

    return applied


def merge_trial_phase_bioequivalence_trial_count(engine: Engine) -> list[str]:
    """将 ``trial_phase_other_bioequivalence_trial_count`` 合并到 ``trial_phase_other_bioequivalence_count``。

    Returns:
        已完成合并的表名列表。
    """
    statistic_tables = (
        "cde_trial_sponsor_statistic",
        "cde_trial_institution_statistic",
        "cde_trial_investigator_statistic",
    )
    inspector = inspect(engine)
    merged: list[str] = []

    for table_name in statistic_tables:
        if not inspector.has_table(table_name):
            continue
        columns = {col["name"] for col in inspector.get_columns(table_name)}
        if "trial_phase_other_bioequivalence_trial_count" not in columns:
            continue
        if "trial_phase_other_bioequivalence_count" in columns:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        f"""
                        UPDATE "{table_name}"
                        SET trial_phase_other_bioequivalence_count =
                            COALESCE(trial_phase_other_bioequivalence_count, 0)
                            + COALESCE(trial_phase_other_bioequivalence_trial_count, 0)
                        """
                    )
                )
        merged.append(table_name)
        logger.debug("  合并列: {}.trial_phase_other_bioequivalence_trial_count", table_name)

    return merged


def merge_trial_phase_other_be_trial_count(engine: Engine) -> list[str]:
    """将 ``trial_phase_other_be_trial_count`` 合并到 ``trial_phase_other_be_count``。

    Returns:
        已完成合并的表名列表。
    """
    statistic_tables = (
        "cde_trial_sponsor_statistic",
        "cde_trial_institution_statistic",
        "cde_trial_investigator_statistic",
    )
    inspector = inspect(engine)
    merged: list[str] = []

    for table_name in statistic_tables:
        if not inspector.has_table(table_name):
            continue
        columns = {col["name"] for col in inspector.get_columns(table_name)}
        if "trial_phase_other_be_trial_count" not in columns:
            continue
        if "trial_phase_other_be_count" in columns:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        f"""
                        UPDATE "{table_name}"
                        SET trial_phase_other_be_count =
                            COALESCE(trial_phase_other_be_count, 0)
                            + COALESCE(trial_phase_other_be_trial_count, 0)
                        """
                    )
                )
        merged.append(table_name)
        logger.debug("  合并列: {}.trial_phase_other_be_trial_count", table_name)

    return merged


def migrate_trials_institution_similarity_target_fields(engine: Engine) -> list[str]:
    """将 ``trials_institution_similarity`` 旧 target 列重命名并回填 ``target_id(uid)`` → ``target_name``。

    旧结构：``target_name`` / ``target_name_len`` / ``target_id``
    新结构：``target_aliase_name`` / ``target_aliase_name_len`` / ``target_name``（institution.name）

    Returns:
        已执行步骤描述列表。
    """
    table_name = "trials_institution_similarity"
    inspector = inspect(engine)
    if not inspector.has_table(table_name):
        return []

    columns = {col["name"] for col in inspector.get_columns(table_name)}
    if "target_aliase_name" in columns:
        return []

    if "target_name" not in columns or "target_id" not in columns:
        return []

    applied: list[str] = []

    # 历史 target_id 存 uid 时，按 trials_institution 回填为 name
    if inspector.has_table("trials_institution"):
        with engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    UPDATE trials_institution_similarity AS s
                    SET target_id = (
                        SELECT i.name
                        FROM trials_institution AS i
                        WHERE TRIM(i.uid) = TRIM(s.target_id)
                        LIMIT 1
                    )
                    WHERE s.target_id IS NOT NULL
                      AND TRIM(s.target_id) != ''
                      AND EXISTS (
                          SELECT 1
                          FROM trials_institution AS i
                          WHERE TRIM(i.uid) = TRIM(s.target_id)
                      )
                    """
                )
            )
            rowcount = int(result.rowcount or 0)
            if rowcount > 0:
                applied.append(f"{table_name}.target_id uid→name 回填 {rowcount} 行")

    rename_pairs = (
        ("target_name", "target_aliase_name"),
        ("target_name_len", "target_aliase_name_len"),
        ("target_id", "target_name"),
    )
    for old_name, new_name in rename_pairs:
        current_cols = {col["name"] for col in inspect(engine).get_columns(table_name)}
        if old_name not in current_cols or new_name in current_cols:
            continue
        with engine.begin() as conn:
            conn.execute(text(f'ALTER TABLE "{table_name}" RENAME COLUMN "{old_name}" TO "{new_name}"'))
        applied.append(f"{table_name}.{old_name}→{new_name}")

    return applied


def drop_extra_columns(engine: Engine, tables: Sequence[Table]) -> list[str]:
    """删除库中存在但 ORM 未定义的列（SQLite 3.35+ ``DROP COLUMN``）。

    Returns:
        已删除列的 ``表名.列名`` 列表。
    """
    inspector = inspect(engine)
    dropped: list[str] = []

    for table in tables:
        if not inspector.has_table(table.name):
            continue
        model_cols = {col.name for col in table.columns}
        db_cols = {col["name"] for col in inspector.get_columns(table.name)}
        for col_name in sorted(db_cols - model_cols):
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE "{table.name}" DROP COLUMN "{col_name}"'))
            dropped.append(f"{table.name}.{col_name}")
            logger.debug("  删除列: {}.{}", table.name, col_name)

    return dropped


def drop_extra_indexes(engine: Engine, tables: Sequence[Table]) -> list[str]:
    """删除库中存在但 ORM 未定义的索引。

    Returns:
        已删除索引的 ``表名:索引名`` 列表。
    """
    inspector = inspect(engine)
    dropped: list[str] = []

    for table in tables:
        if not inspector.has_table(table.name):
            continue
        expected = _expected_index_names(table)
        actual = _actual_index_names(engine, table.name)
        for idx_name in sorted(actual - expected):
            with engine.begin() as conn:
                conn.execute(text(f'DROP INDEX IF EXISTS "{idx_name}"'))
            dropped.append(f"{table.name}:{idx_name}")
            logger.debug("  删除索引: {} ({})", idx_name, table.name)

    return dropped


def create_missing_indexes(engine: Engine, tables: Sequence[Table]) -> None:
    """为已存在的表补齐 ORM 定义但库中缺失的索引（仅新增，不删改）。

    除 ``__table_args__`` 中的 ``Index`` 外，也会为列级 ``unique=True``（如 ``uid``）
    创建 ``uq_{表名}_{列名}`` 命名唯一索引；旧库可能仅有 ``sqlite_autoindex_*``。
    """
    inspector = inspect(engine)
    for table in tables:
        if not inspector.has_table(table.name):
            continue
        actual_indexes = _actual_index_names(engine, table.name)
        for index in table.indexes:
            if index.name in actual_indexes:
                continue
            index.create(bind=engine, checkfirst=True)
            logger.debug("  创建索引: {} ({})", index.name, table.name)
            if index.name:
                actual_indexes.add(str(index.name))

        for idx_name, column in _iter_column_unique_indexes(table):
            if idx_name in actual_indexes:
                continue
            Index(idx_name, column, unique=True).create(bind=engine, checkfirst=True)  # pyrefly: ignore
            logger.debug("  创建唯一索引: {} ({})", idx_name, table.name)


def validate_schema_against_models(engine: Engine, tables: Sequence[Table]) -> None:
    """校验 ORM 所涉表结构与模型一致；不一致时抛出 ``SchemaMismatchError``。

    不做列补齐、索引删除或旧表重命名；缺失的普通索引由 ``create_missing_indexes`` 补齐。
    库中存在 ORM 未定义的额外表（如手工备份表）时不报错；列不一致或 ORM 表存在多余索引时仍须人工同步。
    """
    inspector = inspect(engine)

    errors: list[str] = []

    for table in tables:
        if not inspector.has_table(table.name):
            errors.append(f"缺少表: {table.name}")
            continue

        model_columns = {column.name for column in table.columns}
        db_columns = {column["name"] for column in inspector.get_columns(table.name)}
        missing_columns = model_columns - db_columns
        if missing_columns:
            errors.append(f"表 {table.name} 缺少列: {', '.join(sorted(missing_columns))}")
        extra_columns = db_columns - model_columns
        if extra_columns:
            errors.append(f"表 {table.name} 存在多余列（请执行数据库同步）: {', '.join(sorted(extra_columns))}")

        expected_indexes = _expected_index_names(table)
        actual_indexes = _actual_index_names(engine, table.name)
        missing_indexes = expected_indexes - actual_indexes
        if missing_indexes:
            errors.append(f"表 {table.name} 缺少索引: {', '.join(sorted(missing_indexes))}")
        extra_indexes = actual_indexes - expected_indexes
        if extra_indexes:
            errors.append(f"表 {table.name} 存在遗留/多余索引（请执行数据库同步）: {', '.join(sorted(extra_indexes))}")

    if errors:
        detail = "\n".join(f"  - {item}" for item in errors)
        raise SchemaMismatchError(f"数据库结构与模型不一致:\n{detail}")

"""按数据库文件或 models 子模块创建表（非全库全表）."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from database.setup.migrate import (
    create_missing_columns,
    create_missing_indexes,
    create_missing_tables,
    drop_extra_columns,
    drop_extra_indexes,
    merge_trial_phase_bioequivalence_trial_count,
    merge_trial_phase_other_be_trial_count,
    migrate_trials_institution_similarity_target_fields,
    validate_schema_against_models,
)


def create_tables(
    db_path: str | None = None,
    modules: Sequence[str] | None = None,
) -> None:
    """按 ORM 模型创建缺失表并校验结构（不做自动迁移）.

    默认使用 ``init_db`` 时绑定的路径与模块；也可显式传入 ``db_path`` / ``modules``。

    Args:
        db_path: SQLite 路径；默认取 ``init_db`` 时的路径。
        modules: ``database.models`` 子模块名，如 ``("region",)``；默认由 ``db_path`` 推断。

    Raises:
        RuntimeError: 未调用 ``init_db``。
        ValueError: 无法推断模块且未显式指定 ``modules``。
        SchemaMismatchError: 已有库结构与模型不一致。
    """
    _engine_mod = sys.modules.get("database.engine")
    if _engine_mod is None or _engine_mod.engine is None:
        raise RuntimeError("请先调用 init_db() 初始化引擎")

    from database.setup.registry import get_tables_for_modules, resolve_modules_for_db_path

    path = (db_path or _engine_mod._DEFAULT_DB_PATH or "").strip()

    if modules is not None:
        module_names = tuple(modules)
    elif _engine_mod._BOUND_MODULES is not None and db_path is None:
        module_names = _engine_mod._BOUND_MODULES
    elif path and path != ":memory:":
        module_names = resolve_modules_for_db_path(path)
    else:
        raise ValueError("无法确定要创建的表：请先 init_db(有效 db_path)，或对 create_tables(modules=('region',)) 显式指定 models 子模块。")

    tables = get_tables_for_modules(module_names)
    create_missing_tables(_engine_mod.engine, tables)
    migrate_trials_institution_similarity_target_fields(_engine_mod.engine)
    create_missing_columns(_engine_mod.engine, tables)
    merge_trial_phase_bioequivalence_trial_count(_engine_mod.engine)
    merge_trial_phase_other_be_trial_count(_engine_mod.engine)
    drop_extra_indexes(_engine_mod.engine, tables)
    drop_extra_columns(_engine_mod.engine, tables)
    create_missing_indexes(_engine_mod.engine, tables)
    validate_schema_against_models(_engine_mod.engine, tables)

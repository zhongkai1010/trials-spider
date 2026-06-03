"""按数据库文件或 models 子模块创建表（非全库全表）."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional, Sequence

from databse.model import BaseModel

logger = logging.getLogger(__name__)


def create_tables(
    db_path: Optional[str] = None,
    modules: Optional[Sequence[str]] = None,
) -> None:
    """按数据库文件或 models 子模块创建表（非全库全表）.

    默认使用 ``init_db`` 时绑定的路径与模块；也可显式传入 ``db_path`` / ``modules``。

    Args:
        db_path: SQLite 路径；默认取 ``init_db`` 时的路径。
        modules: ``databse.models`` 子模块名，如 ``("region",)``；默认由 ``db_path`` 推断。

    Raises:
        RuntimeError: 未调用 ``init_db``。
        ValueError: 无法推断模块且未显式指定 ``modules``。
    """
    _engine_mod = sys.modules.get("databse.engine")
    if _engine_mod is None or _engine_mod.engine is None:
        raise RuntimeError("请先调用 init_db() 初始化引擎")

    from databse.setup.registry import get_tables_for_modules, resolve_modules_for_db_path

    path = (db_path or _engine_mod._DEFAULT_DB_PATH or "").strip()

    if modules is not None:
        module_names = tuple(modules)
    elif _engine_mod._BOUND_MODULES is not None and db_path is None:
        module_names = _engine_mod._BOUND_MODULES
    elif path and path != ":memory:":
        module_names = resolve_modules_for_db_path(path)
    else:
        raise ValueError(
            "无法确定要创建的表：请先 init_db(有效 db_path)，"
            "或对 create_tables(modules=('region',)) 显式指定 models 子模块。"
        )

    tables = get_tables_for_modules(module_names)
    table_names = [t.name for t in tables]

    BaseModel.metadata.create_all(bind=_engine_mod.engine, tables=tables)

    from databse.setup.migrate import migrate_missing_columns

    migrate_missing_columns(_engine_mod.engine, tables)

    logger.info(
        "表已创建/验证完成（库=%s，模块=%s，共 %d 张: %s）",
        Path(path).name if path else "?",
        ",".join(module_names),
        len(table_names),
        ", ".join(table_names),
    )

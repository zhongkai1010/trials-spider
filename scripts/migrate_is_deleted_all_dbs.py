"""为所有 spider SQLite 库补齐 is_deleted 列。"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import importlib

_engine_module = importlib.import_module("database.engine")
from database.engine import init_db
from database.setup.migrate import migrate_all_tables_missing_is_deleted, migrate_missing_columns
from database.setup.registry import DB_BASENAME_TO_MODULES, tables_for_db_path
from database.types import DatabaseConfig

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

DATA_DIR = Path(r"D:\projects\trials\data")


def main() -> None:
    for db_name in DB_BASENAME_TO_MODULES:
        db_path = str(DATA_DIR / db_name)
        logger.info("迁移库: {}", db_path)
        init_db(DatabaseConfig(database_path=db_path))
        if _engine_module.engine is None:
            raise RuntimeError("引擎未初始化")
        tables = tables_for_db_path(db_path)
        migrate_missing_columns(_engine_module.engine, tables)
        migrate_all_tables_missing_is_deleted(_engine_module.engine)
    logger.info("全部库 is_deleted 迁移完成")


if __name__ == "__main__":
    main()

"""将 trials-spider-company.db 中遗留的 trials_company_name 迁移到 trials_company_event 并删除旧表。

背景：企业事件汇总表由 trials_company_name 重命名为 trials_company_event，旧库可能仍保留旧表及数据。
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import importlib

_engine_module = importlib.import_module("database.engine")
from sqlalchemy import inspect, text

from database.engine import init_db
from database.setup.migrate import create_missing_indexes, create_missing_tables, validate_schema_against_models
from database.setup.registry import tables_for_db_path
from database.types import DatabaseConfig

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_NAME = "trials-spider-company.db"
OLD_TABLE = "trials_company_name"
NEW_TABLE = "trials_company_event"


def migrate(engine) -> bool:
    """迁移单库；无旧表时返回 False。"""
    inspector = inspect(engine)
    if not inspector.has_table(OLD_TABLE):
        return False

    with engine.begin() as conn:
        old_count = conn.execute(text(f"SELECT COUNT(*) FROM {OLD_TABLE}")).scalar_one()
        new_count = 0
        if inspector.has_table(NEW_TABLE):
            new_count = conn.execute(text(f"SELECT COUNT(*) FROM {NEW_TABLE}")).scalar_one()

        if old_count and new_count == 0:
            cols = [c["name"] for c in inspector.get_columns(OLD_TABLE)]
            col_list = ", ".join(cols)
            conn.execute(text(f"INSERT INTO {NEW_TABLE} ({col_list}) SELECT {col_list} FROM {OLD_TABLE}"))
            logger.info("  已复制 %d 行: %s -> %s", old_count, OLD_TABLE, NEW_TABLE)
        elif old_count and new_count:
            logger.warning(
                "  %s 与 %s 均有数据（%d / %d），跳过复制，仅删除旧表",
                OLD_TABLE,
                NEW_TABLE,
                old_count,
                new_count,
            )

        indexes = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name = :tbl"),
            {"tbl": OLD_TABLE},
        ).fetchall()
        for (idx_name,) in indexes:
            if idx_name.startswith("sqlite_autoindex"):
                continue
            conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
            logger.info("  删除索引: %s", idx_name)

        conn.execute(text(f"DROP TABLE {OLD_TABLE}"))
        logger.info("  删除旧表: %s", OLD_TABLE)

    return True


def main() -> None:
    db_path = str(DATA_DIR / DB_NAME)
    logger.info("迁移库: %s", db_path)
    init_db(DatabaseConfig(database_path=db_path))
    if _engine_module.engine is None:
        raise RuntimeError("引擎未初始化")

    engine = _engine_module.engine
    if migrate(engine):
        tables = tables_for_db_path(db_path)
        create_missing_tables(engine, tables)
        create_missing_indexes(engine, tables)
        validate_schema_against_models(engine, tables)
        logger.info("结构校验通过")
    else:
        logger.info("未发现遗留表 %s，无需迁移", OLD_TABLE)


if __name__ == "__main__":
    main()

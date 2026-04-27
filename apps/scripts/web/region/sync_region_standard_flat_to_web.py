"""同步 region_standard_flat 到 trials-web-api/app.db。

执行逻辑：
1) 固定读取源库：D:/projects/trials-spider/data/spider-region.db
2) 固定写入目标库：D:/projects/trials-web-api/app.db
3) 清空目标表后，全量写入源表数据（同名公共字段）
"""

from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

TABLE_NAME = "region_standard_flat"


def _load_columns(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> list[str]:
    """读取指定表的字段列表。"""
    rows = conn.execute(f"PRAGMA {db_alias}.table_info({table_name})").fetchall()
    return [str(row[1]) for row in rows]


def _build_common_columns(target_cols: list[str], source_cols: list[str]) -> list[str]:
    """按目标表顺序返回源/目标公共字段。"""
    source_set = set(source_cols)
    return [col for col in target_cols if col in source_set]


def main() -> None:
    """执行 region_standard_flat 全量同步。"""
    from apps.scripts.web.constants import DB_PATH_SPIDER_REGION, DB_PATH_WEB_APP

    source_db_path = DB_PATH_SPIDER_REGION
    target_db_path = DB_PATH_WEB_APP

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger = logging.getLogger("sync_region_standard_flat_to_web")

    if not source_db_path.exists():
        raise FileNotFoundError(f"源库不存在: {source_db_path}")
    if not target_db_path.exists():
        raise FileNotFoundError(f"目标库不存在: {target_db_path}")

    logger.info("开始同步表: %s", TABLE_NAME)
    logger.info("源库: %s", source_db_path)
    logger.info("目标库: %s", target_db_path)

    conn = sqlite3.connect(str(target_db_path))
    try:
        conn.execute(f"ATTACH DATABASE '{source_db_path.as_posix()}' AS src")
        target_cols = _load_columns(conn, TABLE_NAME, db_alias="main")
        source_cols = _load_columns(conn, TABLE_NAME, db_alias="src")
        common_cols = _build_common_columns(target_cols, source_cols)
        if not common_cols:
            raise ValueError(f"源表与目标表没有公共字段: {TABLE_NAME}")

        col_list = ", ".join(common_cols)

        conn.execute("BEGIN")
        try:
            conn.execute(f"DELETE FROM {TABLE_NAME}")
            conn.execute(
                f"""
                INSERT INTO {TABLE_NAME} ({col_list})
                SELECT {col_list}
                FROM src.{TABLE_NAME}
                """
            )
            src_count = conn.execute(f"SELECT COUNT(1) FROM src.{TABLE_NAME}").fetchone()[0]
            dst_count = conn.execute(f"SELECT COUNT(1) FROM {TABLE_NAME}").fetchone()[0]
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.execute("DETACH DATABASE src")
    finally:
        conn.close()

    logger.info("同步完成: source_count=%d, target_count=%d", src_count, dst_count)


if __name__ == "__main__":
    main()

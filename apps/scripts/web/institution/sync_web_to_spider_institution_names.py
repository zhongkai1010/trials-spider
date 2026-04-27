"""反向同步 trials_standard_institution -> trials_institution_names。

同步规则：
1) 清空 trials-spider.db 中的 trials_standard_institutions。
2) 将 app.db 中的 trials_standard_institution 全量迁移到 trials-spider.db 的 trials_institution_names。
"""

from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SOURCE_TABLE = "trials_standard_institution"
TARGET_TABLE = "trials_institution_names"
CLEAR_TABLE = "trials_standard_institutions"


def _load_columns(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> list[str]:
    rows = conn.execute(f"PRAGMA {db_alias}.table_info({table_name})").fetchall()
    return [str(row[1]) for row in rows]


def _build_common_columns(target_cols: list[str], source_cols: list[str]) -> list[str]:
    source_set = set(source_cols)
    return [col for col in target_cols if col in source_set]


def main() -> None:
    from apps.scripts.web.constants import DB_PATH_TRIALS_SPIDER, DB_PATH_WEB_APP
    from common.tqdm import create_tqdm

    spider_db_path = DB_PATH_TRIALS_SPIDER
    web_db_path = DB_PATH_WEB_APP

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

    if not spider_db_path.exists():
        raise FileNotFoundError(f"trials-spider.db 不存在: {spider_db_path}")
    if not web_db_path.exists():
        raise FileNotFoundError(f"app.db 不存在: {web_db_path}")

    conn = sqlite3.connect(str(spider_db_path))
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f"ATTACH DATABASE '{web_db_path.as_posix()}' AS web")

        target_cols = _load_columns(conn, TARGET_TABLE, db_alias="main")
        source_cols = _load_columns(conn, SOURCE_TABLE, db_alias="web")
        common_cols = _build_common_columns(target_cols, source_cols)
        if not common_cols:
            raise ValueError(f"源/目标表无公共字段: {SOURCE_TABLE} -> {TARGET_TABLE}")

        col_list = ", ".join(common_cols)
        source_rows = conn.execute(f"SELECT {col_list} FROM web.{SOURCE_TABLE}").fetchall()

        inserted = 0
        conn.execute("BEGIN")
        try:
            # 先按要求清空标准机构表
            conn.execute(f"DELETE FROM {CLEAR_TABLE}")

            pbar = create_tqdm(
                total=len(source_rows),
                desc="反向同步机构名称",
                unit="条",
                ncols=120,
                leave=True,
                position=0,
            )
            try:
                placeholders = ", ".join(["?"] * len(common_cols))
                for row_obj in source_rows:
                    row = dict(row_obj)
                    values = tuple(row[col] for col in common_cols)
                    conn.execute(
                        f"INSERT INTO {TARGET_TABLE} ({col_list}) VALUES ({placeholders})",
                        values,
                    )
                    inserted += 1
                    pbar.update(1)
            finally:
                pbar.close()

            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.execute("DETACH DATABASE web")
    finally:
        conn.close()

    logging.info("反向同步完成: source=%d inserted=%d", len(source_rows), inserted)


if __name__ == "__main__":
    main()

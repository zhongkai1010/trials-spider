"""同步 cde_trials_investigators 到 web 库 cde_trial_investigator。"""

from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SOURCE_TABLE = "cde_trials_investigators"
TARGET_TABLE = "cde_trial_investigator"


def _load_columns(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> list[str]:
    rows = conn.execute(f"PRAGMA {db_alias}.table_info({table_name})").fetchall()
    return [str(row[1]) for row in rows]


def _build_common_columns(target_cols: list[str], source_cols: list[str]) -> list[str]:
    source_set = set(source_cols)
    return [col for col in target_cols if col in source_set]


def main() -> None:
    from apps.scripts.web.constants import DB_PATH_SPIDER_CDE, DB_PATH_WEB_APP
    from common.tqdm import create_tqdm

    source_db_path = DB_PATH_SPIDER_CDE
    target_db_path = DB_PATH_WEB_APP

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger = logging.getLogger("sync_cde_trials_investigators_to_web")

    if not source_db_path.exists():
        raise FileNotFoundError(f"源库不存在: {source_db_path}")
    if not target_db_path.exists():
        raise FileNotFoundError(f"目标库不存在: {target_db_path}")

    conn = sqlite3.connect(str(target_db_path))
    try:
        conn.execute(f"ATTACH DATABASE '{source_db_path.as_posix()}' AS src")
        target_cols = _load_columns(conn, TARGET_TABLE, db_alias="main")
        source_cols = _load_columns(conn, SOURCE_TABLE, db_alias="src")
        common_cols = _build_common_columns(target_cols, source_cols)
        if not common_cols:
            raise ValueError(f"源/目标表无公共字段: {SOURCE_TABLE} -> {TARGET_TABLE}")
        if "id" not in common_cols:
            raise ValueError("公共字段缺少 id，无法回写 is_sync")

        col_list = ", ".join(common_cols)
        source_rows = conn.execute(
            f"""
            SELECT {col_list}
            FROM src.{SOURCE_TABLE}
            WHERE is_sync = 0
            """
        ).fetchall()

        inserted = 0
        skipped = 0
        marked_sync = 0

        conn.execute("BEGIN")
        try:
            pbar = create_tqdm(
                total=len(source_rows),
                desc="同步 cde_trials_investigators",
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
                    cursor = conn.execute(
                        f"INSERT OR IGNORE INTO {TARGET_TABLE} ({col_list}) VALUES ({placeholders})",
                        values,
                    )
                    if cursor.rowcount == 1:
                        inserted += 1
                    else:
                        skipped += 1

                    conn.execute(
                        f"UPDATE src.{SOURCE_TABLE} SET is_sync = 1 WHERE id = ?",
                        (row["id"],),
                    )
                    marked_sync += 1
                    pbar.update(1)
            finally:
                pbar.close()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.execute("DETACH DATABASE src")
    finally:
        conn.close()

    logger.info(
        "同步完成: pending=%d inserted=%d skipped=%d marked_sync=%d",
        len(source_rows),
        inserted,
        skipped,
        marked_sync,
    )


if __name__ == "__main__":
    main()

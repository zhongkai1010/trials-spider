"""同步 trials_institution_names -> trials_institution_name（不清空目标表）。

同步规则：
1) 仅处理源表中 is_sync=0 的记录。
2) 目标表按 (name, source, third_party_id) 判重：
   - 已存在：跳过插入；
   - 不存在：执行插入。
3) 无论是否已存在，均将源表该记录 is_sync 更新为 1，避免重复处理。
"""

from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SOURCE_TABLE = "trials_institution_names"
TARGET_TABLE = "trials_institution_name"


def _load_columns(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> list[str]:
    """读取指定表字段。"""
    rows = conn.execute(f"PRAGMA {db_alias}.table_info({table_name})").fetchall()
    return [str(row[1]) for row in rows]


def _build_common_columns(target_cols: list[str], source_cols: list[str]) -> list[str]:
    """按目标表顺序返回源/目标公共字段。"""
    source_set = set(source_cols)
    return [col for col in target_cols if col in source_set]


def main() -> None:
    """执行 trials_institution_names 到 trials_institution_name 的同步。"""
    from apps.scripts.web.constants import DB_PATH_TRIALS_SPIDER, DB_PATH_WEB_APP
    from common.tqdm import create_tqdm

    source_db_path = DB_PATH_TRIALS_SPIDER
    target_db_path = DB_PATH_WEB_APP

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

    if not source_db_path.exists():
        raise FileNotFoundError(f"源库不存在: {source_db_path}")
    if not target_db_path.exists():
        raise FileNotFoundError(f"目标库不存在: {target_db_path}")

    conn = sqlite3.connect(str(target_db_path))
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f"ATTACH DATABASE '{source_db_path.as_posix()}' AS src")

        target_cols = _load_columns(conn, TARGET_TABLE, db_alias="main")
        source_cols = _load_columns(conn, SOURCE_TABLE, db_alias="src")
        common_cols = _build_common_columns(target_cols, source_cols)
        if not common_cols:
            raise ValueError(f"源/目标表无公共字段: {SOURCE_TABLE} -> {TARGET_TABLE}")
        if "id" not in common_cols:
            raise ValueError("当前脚本要求公共字段包含 id")

        col_list = ", ".join(common_cols)
        src_rows = conn.execute(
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
                total=len(src_rows),
                desc="同步机构名称",
                unit="条",
                ncols=120,
                leave=True,
                position=0,
            )
            try:
                for src_row_obj in src_rows:
                    src_row = dict(src_row_obj)
                    row_id = src_row.get("id")
                    name = src_row.get("name")
                    source = src_row.get("source")
                    third_party_id = src_row.get("third_party_id")

                    exists_row = conn.execute(
                        f"""
                        SELECT id
                        FROM {TARGET_TABLE}
                        WHERE name = ?
                          AND source = ?
                          AND third_party_id = ?
                        LIMIT 1
                        """,
                        (name, source, third_party_id),
                    ).fetchone()

                    if exists_row is None:
                        placeholders = ", ".join(["?"] * len(common_cols))
                        values = tuple(src_row[col] for col in common_cols)
                        conn.execute(
                            f"INSERT INTO {TARGET_TABLE} ({col_list}) VALUES ({placeholders})",
                            values,
                        )
                        inserted += 1
                    else:
                        skipped += 1

                    # 目标已存在也视为已同步，避免下一次重复扫描
                    conn.execute(
                        f"UPDATE src.{SOURCE_TABLE} SET is_sync = 1 WHERE id = ?",
                        (row_id,),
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

    logging.info(
        "同步完成: pending=%d inserted=%d skipped=%d marked_sync=%d",
        len(src_rows),
        inserted,
        skipped,
        marked_sync,
    )


if __name__ == "__main__":
    main()

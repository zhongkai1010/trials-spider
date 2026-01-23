"""cde_trials_deletion_log 表：缺失文件记录。"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from common.sqlite import DatabaseConfig, SQLiteClient


def log_missing_files_to_cde_trials_deletion_log(
    database_path: Union[str, Path],
    save_dir: Path,
    collect_time: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
) -> int:
    """
    从 cde_trials 取全部 registration_number，与 save_dir 下 *.html 的 stem 比对；
    在库中但目录下无对应文件的，写入 cde_trials_deletion_log。
    collect_time 默认当前时间，格式 YYYY-MM-DD HH:MM:SS。返回写入条数。
    """
    path_str = str(database_path).strip() if database_path else ""
    if not path_str:
        if logger:
            logger.debug("database_path 为空，跳过缺失文件删除记录")
        return 0
    collect_time = collect_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_stems: set = set()
    if save_dir.exists() and save_dir.is_dir():
        for f in save_dir.glob("*.html"):
            if f.is_file():
                file_stems.add(f.stem)
    config = DatabaseConfig(use_wal_mode=True, create_if_not_exists=True)
    db = SQLiteClient(path_str, config)
    try:
        cur = db.execute("SELECT registration_number FROM cde_trials")
        rows = cur.fetchall()
        db_regs = [row["registration_number"] for row in rows if row["registration_number"]]
        missing = [rn for rn in db_regs if (rn or "").strip() and (rn or "").strip() not in file_stems]
        n = 0
        for rn in missing:
            rn = (rn or "").strip()
            if not rn:
                continue
            db.execute_and_commit(
                "INSERT INTO cde_trials_deletion_logs (registration_number, collect_time) VALUES (?, ?)",
                (rn, collect_time),
            )
            n += 1
        return n
    except Exception as e:
        if logger:
            logger.warning("缺失文件比对或写入 cde_trials_deletion_logs 失败: %s", e)
        return 0
    finally:
        db.close()

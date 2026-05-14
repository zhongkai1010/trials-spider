"""CDE 4_compare 单段任务：仅提供 task(start, end, compare_config, ...) 供 run 调用。

逐个读取 HTML、与库中记录比对；按 db_batch_size 批量提交变更日志；返回 (成功数, 失败数, 写入条数)。
"""

import logging
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_trials import fetch_cde_trial_for_compare
from database.cde_trials_change_logs import upsert_cde_trials_change_log_batch
from utils.compare import build_change_log_row_db_compare, has_diff
from utils.page import parse_from_html


def task(
    start: int,
    end: int,
    compare_config: Any,
    logger: logging.Logger,
    *,
    items: List[Tuple[str, str]],
    compare_date: str,
    thread_index: Optional[int] = None,
) -> Tuple[int, int, int]:
    """处理 [start, end] 区间：按文件顺序逐个读入、解析、比对；按 db_batch_size 批量提交变更日志。

    仅由 run.py 在线程池中调用。

    Args:
        start: 起始下标（含）
        end: 结束下标（含）
        compare_config: 比较配置（含 download_dir、database_path、db_batch_size）
        logger: 日志
        items: (stem, reg_no) 列表，由 run 收集
        compare_date: 比较日期时间字符串，由 run 统一生成
        thread_index: 线程序号（0-based），用于多进度条 position，None 则不显示进度条

    Returns:
        (成功数, 失败数, 写入变更日志条数)
    """
    download_dir = Path(compare_config.download_dir)
    db_batch_size = max(1, getattr(compare_config, "db_batch_size", 1000))
    count = end - start + 1
    pbar = None
    if thread_index is not None:
        pbar = create_tqdm(
            total=count,
            desc=f"{compare_config.name}[{start + 1}-{end}]",
            unit="个",
            position=thread_index,
            leave=True,
        )
    success = 0
    errors = 0
    written_total = 0
    batch_rows: List[Dict[str, Any]] = []
    try:
        with closing(SQLiteClient(compare_config.database_path, compare_config)) as db:
            for j in range(start, end + 1):
                stem, reg_no = items[j]
                file_path = download_dir / f"{stem}.html"
                if not file_path.is_file():
                    errors += 1
                    if pbar:
                        pbar.update(1)
                    continue
                try:
                    html = file_path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    errors += 1
                    if pbar:
                        pbar.update(1)
                    continue
                try:
                    new_data = parse_from_html(html)
                except (ValueError, OSError):
                    errors += 1
                    if pbar:
                        pbar.update(1)
                    continue
                result = fetch_cde_trial_for_compare(db, reg_no)
                if result is None:
                    if pbar:
                        pbar.update(1)
                    continue
                old_data, updated_at = result
                if not has_diff(old_data, new_data):
                    success += 1
                    if pbar:
                        pbar.update(1)
                    continue
                logger.info("  有差异: %s", reg_no)
                row = build_change_log_row_db_compare(
                    reg_no,
                    updated_at or "",
                    compare_date,
                    old_data,
                    new_data,
                )
                batch_rows.append(row)
                success += 1
                if pbar:
                    pbar.update(1)
                if len(batch_rows) >= db_batch_size:
                    upsert_cde_trials_change_log_batch(db, batch_rows)
                    written_total += len(batch_rows)
                    batch_rows = []
            if batch_rows:
                upsert_cde_trials_change_log_batch(db, batch_rows)
                written_total += len(batch_rows)
    finally:
        if pbar is not None:
            pbar.close()
    return success, errors, written_total

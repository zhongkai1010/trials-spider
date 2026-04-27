"""CDE 4_compare 单段任务：仅提供 task(start, end, compare_config, ...) 供 run 调用。

按 file_batch_size 批量打开文件、按 db_batch_size 批量提交变更日志；返回 (成功数, 失败数, 写入条数)。
"""

import asyncio
import logging
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.database import SQLiteClient
from common.file import read_files_batch_async
from common.tqdm import create_tqdm
from database.cde_trials_change_logs import upsert_cde_trials_change_log_batch
from database.cde_trials import fetch_cde_trial_for_compare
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
    """处理 [start, end] 区间：按 file_batch_size 批量读文件、比对、按 db_batch_size 批量提交变更日志。

    仅由 run.py 在线程池中调用。

    Args:
        start: 起始下标（含）
        end: 结束下标（含）
        compare_config: 比较配置（含 download_dir、database_path、db_batch_size、file_batch_size）
        logger: 日志
        items: (stem, reg_no) 列表，由 run 收集
        compare_date: 比较日期时间字符串，由 run 统一生成
        thread_index: 线程序号（0-based），用于多进度条 position，None 则不显示进度条

    Returns:
        (成功数, 失败数, 写入变更日志条数)
    """
    download_dir = Path(compare_config.download_dir)
    db_batch_size = max(1, getattr(compare_config, "db_batch_size", 1000))
    file_batch_size = max(1, getattr(compare_config, "file_batch_size", 50))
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
    try:
        with closing(SQLiteClient(compare_config.database_path, compare_config)) as db:
            i = start
            while i <= end:
                # 批量读取文件到缓存（异步，每批 file_batch_size 个文件）
                batch_end = min(i + file_batch_size - 1, end)
                file_paths: List[Path] = []
                path_to_reg: Dict[Path, str] = {}  # {file_path: reg_no}
                for j in range(i, batch_end + 1):
                    stem, reg_no = items[j]
                    file_path = download_dir / f"{stem}.html"
                    if file_path.is_file():
                        file_paths.append(file_path)
                        path_to_reg[file_path] = reg_no
                # 异步批量读取文件内容（限制并发数，避免 Too many open files）
                html_contents: Dict[Path, str] = {}
                if file_paths:
                    process_id = thread_index if thread_index is not None else 0
                    # 每次同时打开 file_batch_size 个文件（避免 Too many open files）

                    async def _read_batch_chunks() -> Dict[Path, str]:
                        """分批异步读取文件，每批最多 file_batch_size 个句柄。"""
                        all_results: Dict[Path, str] = {}
                        for chunk_start in range(0, len(file_paths), file_batch_size):
                            chunk = file_paths[chunk_start : chunk_start + file_batch_size]
                            chunk_results = await read_files_batch_async(chunk, "utf-8", logger, process_id)
                            all_results.update(chunk_results)
                        return all_results

                    html_contents = asyncio.run(_read_batch_chunks())
                # 解析 HTML 并缓存
                file_cache: Dict[str, Dict[str, Any]] = {}  # {reg_no: parsed_data}
                for file_path, html in html_contents.items():
                    reg_no = path_to_reg.get(file_path)
                    if reg_no:
                        try:
                            parsed_data = parse_from_html(html)
                            file_cache[reg_no] = parsed_data
                        except (ValueError, OSError):
                            pass
                # 处理缓存中的文件：比对并批量提交
                batch_rows: List[Dict[str, Any]] = []
                for j in range(i, batch_end + 1):
                    stem, reg_no = items[j]
                    if reg_no not in file_cache:
                        # 文件读取失败或不存在
                        errors += 1
                        if pbar:
                            pbar.update(1)
                        continue
                    new_data = file_cache[reg_no]
                    result = fetch_cde_trial_for_compare(db, reg_no)
                    if result is None:
                        # 数据库中无对应记录，跳过
                        if pbar:
                            pbar.update(1)
                        continue
                    old_data, updated_at = result
                    if not has_diff(old_data, new_data):
                        # 无差异
                        success += 1
                        if pbar:
                            pbar.update(1)
                        continue
                    # 有差异，记录并加入批量提交列表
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
                    # 达到 db_batch_size 则批量提交
                    if len(batch_rows) >= db_batch_size:
                        upsert_cde_trials_change_log_batch(db, batch_rows)
                        written_total += len(batch_rows)
                        batch_rows = []
                # 剩余变更日志批量提交
                if batch_rows:
                    upsert_cde_trials_change_log_batch(db, batch_rows)
                    written_total += len(batch_rows)
                i = batch_end + 1
    finally:
        if pbar is not None:
            pbar.close()
    return success, errors, written_total

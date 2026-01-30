"""CTR 解析任务: 按文件范围多线程处理."""

import logging
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from queue import Full, Queue
from typing import Dict, List, Optional, Tuple

from common.database import DatabaseConfig, SQLiteClient
from common.file import delete_file, get_file_content
from database.trials_details import (
    insert_or_replace_ctr_trials_details,
    update_ctr_trials_details_is_parsed,
)
from utils.constants import RESULT_KEY_ERROR_COUNT, RESULT_KEY_SUCCESS_COUNT
from utils.html import parse_from_html
from utils.log import (
    format_data_insert_success,
    format_data_update_success,
    format_file_process_error,
    format_file_process_error_simple,
    format_file_process_failed,
    format_file_process_skipped,
    format_file_process_success,
    format_file_save_error,
)


@dataclass(frozen=True)
class FileProcessOptions:
    database_path: str
    delete_source_file: bool
    save_path: Optional[str] = None
    use_wal_mode: bool = True
    busy_timeout_ms: int = 30000


def process_single_file(
    file: Path,
    options: FileProcessOptions,
    db: Optional[SQLiteClient] = None,
) -> Tuple[bool, bool]:
    """处理单个 HTML：读取、解析、写入、可选复制/删除。返回 (成功, 是否跳过)。"""
    log = logging.getLogger(__name__)

    def _run(active_db: SQLiteClient) -> Tuple[bool, bool]:
        html_content = get_file_content(str(file), encoding="utf-8")
        parsed = parse_from_html(html_content)
        registration_number = parsed.get("registration_number", "")
        if not registration_number:
            return False, True

        is_inserted = insert_or_replace_ctr_trials_details(active_db, parsed)
        if is_inserted:
            log.info("  %s", format_data_insert_success(registration_number))
        else:
            log.info("  %s", format_data_update_success(registration_number))

        if options.save_path:
            try:
                save_path_obj = Path(options.save_path)
                save_path_obj.mkdir(parents=True, exist_ok=True)
                dest = save_path_obj / file.name
                shutil.copy2(str(file), str(dest))
            except OSError as e:
                log.error("  %s", format_file_save_error(options.save_path, str(e)))

        if options.delete_source_file:
            try:
                delete_file(str(file))
            except OSError:
                pass

        return True, False

    try:
        if db is not None:
            return _run(db)
        cfg = DatabaseConfig(
            use_wal_mode=options.use_wal_mode,
            create_if_not_exists=True,
            busy_timeout_ms=options.busy_timeout_ms,
        )
        with closing(SQLiteClient(options.database_path, cfg)) as managed_db:
            return _run(managed_db)
    except sqlite3.Error as e:
        log = logging.getLogger(__name__)
        fn = file.name if hasattr(file, "name") else str(file)
        log.error("  %s", format_file_process_error_simple(fn, str(e)))
        return False, False


def process_files_range(
    file_list: List[str],
    start_index: int,
    end_index: int,
    thread_id: int,
    options: FileProcessOptions,
    progress_queue: Optional[Queue[int | None]] = None,
) -> Dict[str, int | str]:
    log = logging.getLogger(__name__)

    paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    success_count = 0
    error_count = 0

    cfg = DatabaseConfig(
        use_wal_mode=options.use_wal_mode,
        create_if_not_exists=True,
        busy_timeout_ms=options.busy_timeout_ms,
    )
    with closing(SQLiteClient(options.database_path, cfg)) as db:
        for i in range(start_index, end_index + 1):
            if i >= len(paths):
                break
            file = paths[i]
            fn = file.name if hasattr(file, "name") else str(file)
            registration_number = fn[:-5] if fn.endswith(".html") else None

            try:
                success, skipped = process_single_file(file, options, db=db)
                if skipped:
                    error_count += 1
                    log.warning("  %s", format_file_process_skipped(thread_id, fn))
                elif success:
                    success_count += 1
                    log.info("  %s", format_file_process_success(thread_id, fn))
                    if registration_number:
                        try:
                            update_ctr_trials_details_is_parsed(db, registration_number, is_parsed=1)
                        except sqlite3.Error as e:
                            log.warning("  线程 %s 更新 is_parsed 失败: 注册号=%s, 错误=%s", thread_id, registration_number, e)
                else:
                    error_count += 1
                    log.error("  %s", format_file_process_failed(thread_id, fn))

                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Full:
                        pass
            except (ValueError, OSError, sqlite3.Error) as e:
                error_count += 1
                log.error("  %s", format_file_process_error(thread_id, fn, str(e)))
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Full:
                        pass

    return {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        RESULT_KEY_SUCCESS_COUNT: success_count,
        RESULT_KEY_ERROR_COUNT: error_count,
        "status": "completed",
    }

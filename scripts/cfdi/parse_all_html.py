"""临时脚本：解析本地 CFDI 机构 HTML 并写入 cfdi_institution。

用法::

    python scripts/cfdi/parse_all_html.py

所有参数写死在下方配置区，不读 config.ini。
解析逻辑同 worker ``7_parser``；若库中无对应备案号则新增记录，否则更新字段。
库中已有记录且 ``is_download=1`` 时跳过，不根据本地 HTML 覆盖。
异常写入 ``logs/parse_all_html_YYYYMMDD_HHMMSS.log``。
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

_script_file = Path(__file__).resolve()
_SCRIPT_DIR = _script_file.parent
_TRIALS_SPIDER_ROOT = _SCRIPT_DIR.parents[1]
for _path in (_TRIALS_SPIDER_ROOT, _SCRIPT_DIR):
    _path_str = str(_path)
    if _path_str not in sys.path:
        sys.path.insert(0, _path_str)

try:
    from loguru import logger as _loguru_logger

    _loguru_logger.remove()
    _loguru_logger.add(sys.stderr, level="WARNING")
except ImportError:
    pass

_PROJECT_ROOT = _TRIALS_SPIDER_ROOT

from apps.cfdi.utils.page import parse_from_html
from common.file import get_file_content
from common.thread import split_tasks
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.models import CFDIInstitution
from database.repositories.cfdi.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import retry_on_database_lock

# 与 worker 7_parser 一致的可更新字段
_ALLOWED_FIELDS = [
    "institution_name",
    "institution_level",
    "address",
    "other_address",
    "contact_person",
    "contact_info",
    "first_registration_time",
    "registration_time",
    "cancellation_registration_time",
    "registration_status",
    "registered_specialty_and_principal_investigator",
    "supervision_inspection_info",
]

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-cfdi.db")
HTML_DIR = r"D:\药物和医疗器械临床试验机构备案系统\all"
FILE_ENCODING = "utf-8"
THREAD_COUNT = 10
BUSY_TIMEOUT_MS = 30000
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.3

_COMMIT_LOCK = Lock()
_error_log: ScriptErrorLog | None = None


class ScriptErrorLog:
    """线程安全的文件异常日志。"""

    def __init__(self, script_dir: Path, log_prefix: str) -> None:
        self._script_dir = script_dir
        self._log_prefix = log_prefix
        self._path: Path | None = None
        self._logger: logging.Logger | None = None
        self._lock = Lock()

    def setup(self) -> Path:
        """创建带时间戳的日志文件并返回路径。"""
        log_dir = self._script_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        self._path = log_dir / f"{self._log_prefix}_{datetime.now():%Y%m%d_%H%M%S}.log"
        logger = logging.getLogger(self._log_prefix)
        logger.setLevel(logging.DEBUG)
        logger.handlers.clear()
        handler = logging.FileHandler(self._path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
        logger.addHandler(handler)
        logger.propagate = False
        self._logger = logger
        return self._path

    @property
    def path(self) -> Path | None:
        return self._path

    def write(self, message: str, *, exc: BaseException | None = None) -> None:
        """线程安全写入一条异常摘要。"""
        with self._lock:
            if self._logger is None:
                return
            if exc is not None:
                message = f"{message} | {type(exc).__name__}: {exc}"
            self._logger.error(message)


def make_db_config(
    database_path: str,
    *,
    busy_timeout_ms: int = 30000,
    db_max_retries: int = 5,
    db_retry_delay: float = 0.3,
) -> DatabaseConfig:
    """根据脚本内写死的路径构造 ``DatabaseConfig``。"""
    return DatabaseConfig(
        database_path=database_path,
        create_if_not_exists=True,
        use_wal_mode=True,
        busy_timeout_ms=busy_timeout_ms,
        db_max_retries=db_max_retries,
        db_retry_delay=db_retry_delay,
    )


def run_locked_db_write(
    lock: Lock,
    op: Callable[[], None],
    *,
    max_retries: int = 5,
    retry_delay: float = 0.3,
    desc: str = "cfdi db write",
) -> None:
    """在写锁内执行数据库写入，遇 database locked 时重试。"""

    def _locked() -> None:
        with lock:
            op()

    retry_on_database_lock(
        _locked,
        desc=desc,
        max_retries=max_retries,
        retry_delay=retry_delay,
    )


def main() -> int:
    """脚本入口：多线程解析 HTML 并 upsert 到 cfdi_institution。

    Returns:
        进程退出码；HTML 目录不存在时返回 1，否则 0。
    """
    global _error_log

    html_dir = Path(HTML_DIR)
    if not html_dir.is_dir():
        print(f"错误: 目录不存在: {HTML_DIR}")
        return 1

    html_files = sorted(html_dir.glob("*.html"), key=lambda p: p.name)
    registration_numbers = [f.stem for f in html_files if f.is_file()]
    total_count = len(registration_numbers)
    if total_count == 0:
        print(f"目录 {HTML_DIR} 下无 HTML 文件")
        return 0

    _error_log = ScriptErrorLog(_SCRIPT_DIR, "parse_all_html")
    log_path = _error_log.setup()
    db_config = make_db_config(
        DB_PATH,
        busy_timeout_ms=BUSY_TIMEOUT_MS,
        db_max_retries=DB_MAX_RETRIES,
        db_retry_delay=DB_RETRY_DELAY,
    )

    print("CFDI 本地 HTML 解析入库")
    print(f"  HTML 目录: {HTML_DIR}")
    print(f"  数据库: {DB_PATH}")
    print(f"  线程: {THREAD_COUNT}")
    print(f"  待处理文件: {total_count}")
    print(f"  日志: {log_path}")

    init_db(db_config)
    create_tables()

    task_ranges = split_tasks(total_count, THREAD_COUNT, start_index=0)
    results: list[dict[str, int]] = []

    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        futures: dict[Future[dict[str, int]], int] = {
            executor.submit(
                _process_range,
                registration_numbers,
                html_dir,
                start,
                end,
                idx + 1,
                idx + 1,
            ): idx
            for idx, (start, end) in enumerate(task_ranges)
        }
        for future in as_completed(futures):
            thread_idx = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                if _error_log is not None:
                    _error_log.write(f"[线程崩溃] 线程{thread_idx + 1}", exc=exc)
                results.append({"inserted": 0, "updated": 0, "skipped": 0, "error": 0})

    inserted = sum(r.get("inserted", 0) for r in results)
    updated = sum(r.get("updated", 0) for r in results)
    skipped = sum(r.get("skipped", 0) for r in results)
    errors = sum(r.get("error", 0) for r in results)
    print(f"\n完成: 新增={inserted}, 更新={updated}, 跳过={skipped}, 失败={errors}, 总计={total_count}")
    if errors > 0 and log_path is not None:
        print(f"  异常详情: {log_path}")
    return 0


def _process_range(
    registration_numbers: list[str],
    html_dir: Path,
    start_index: int,
    end_index: int,
    process_id: int,
    position: int,
) -> dict[str, int]:
    """处理备案号闭区间 ``[start_index, end_index]``。"""
    slice_regs = registration_numbers[start_index : end_index + 1]
    if not slice_regs:
        return {"inserted": 0, "updated": 0, "skipped": 0, "error": 0}

    inserted = 0
    updated = 0
    skipped = 0
    error = 0

    db_config = make_db_config(
        DB_PATH,
        busy_timeout_ms=BUSY_TIMEOUT_MS,
        db_max_retries=DB_MAX_RETRIES,
        db_retry_delay=DB_RETRY_DELAY,
    )
    init_db(db_config)

    pbar = create_tqdm(
        total=len(slice_regs),
        desc=f"解析[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )

    with get_session_local()() as session:
        repo = CFDIInstitutionRepository(session)
        for reg_no in slice_regs:
            try:
                outcome = _process_single_institution(reg_no, html_dir, repo)
                if outcome == "inserted":
                    inserted += 1
                elif outcome == "updated":
                    updated += 1
                elif outcome == "skipped":
                    skipped += 1
                else:
                    error += 1
            except Exception as exc:
                error += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[解析异常] 线程{process_id} registration_number={reg_no}",
                        exc=exc,
                    )
            pbar.update(1)

    pbar.close()
    return {"inserted": inserted, "updated": updated, "skipped": skipped, "error": error}


def _process_single_institution(
    registration_number: str,
    html_dir: Path,
    repo: CFDIInstitutionRepository,
) -> str:
    """解析单个 HTML 并 upsert 机构记录。

    库中已有记录且 ``is_download=1`` 时跳过，不根据本地 HTML 覆盖；
    其余情况解析文件写库，并设置 ``is_download=1``、``is_parsed=1``。

    Returns:
        ``inserted`` / ``updated`` / ``skipped`` / ``error``。
    """
    html_file = html_dir / f"{registration_number}.html"
    if not html_file.is_file():
        return "error"

    skip_holder: list[bool] = [False]

    def _check_skip() -> None:
        existing = repo.get_or_none(registration_number=registration_number)
        skip_holder[0] = existing is not None and int(getattr(existing, "is_download") or 0) == 1

    run_locked_db_write(
        _COMMIT_LOCK,
        _check_skip,
        max_retries=DB_MAX_RETRIES,
        retry_delay=DB_RETRY_DELAY,
        desc="cfdi institution skip check",
    )
    if skip_holder[0]:
        return "skipped"

    html_content = get_file_content(str(html_file), encoding=FILE_ENCODING)
    parsed_data = parse_from_html(html_content, registration_number)
    if not parsed_data:
        return "skipped"

    update_data: dict[str, Any] = {
        **{field: parsed_data[field] for field in _ALLOWED_FIELDS if field in parsed_data},
        "is_download": 1,
        "is_parsed": 1,
    }

    result_holder: list[str] = ["error"]

    def _write() -> None:
        existing = repo.get_or_none(registration_number=registration_number)
        if existing is not None:
            repo.update_institution_data(registration_number, update_data)
            result_holder[0] = "updated"
            return
        kwargs: dict[str, Any] = {
            "registration_number": registration_number,
            "is_download": 1,
            "is_parsed": 1,
            "is_manual": 0,
            "is_deleted": 0,
            "is_update": 0,
        }
        for field in _ALLOWED_FIELDS:
            kwargs[field] = update_data.get(field, "") or ""
        repo.session.add(CFDIInstitution(**kwargs))
        repo._finalize(commit=True)
        result_holder[0] = "inserted"

    run_locked_db_write(
        _COMMIT_LOCK,
        _write,
        max_retries=DB_MAX_RETRIES,
        retry_delay=DB_RETRY_DELAY,
        desc="cfdi institution upsert",
    )
    return result_holder[0]


if __name__ == "__main__":
    raise SystemExit(main())

"""临时脚本：从 cfdi_institution 按步骤提取监督检查与研究者子表。

用法::

    python scripts/cfdi/extract_all.py
    python scripts/cfdi/extract_all.py inspection
    python scripts/cfdi/extract_all.py investigator

步骤顺序（与 worker 12、11 一致）：
1. inspection → cfdi_inspection
2. investigator → cfdi_investigator

所有参数写死在下方配置区，不读 config.ini。
异常写入 ``logs/extract_all_YYYYMMDD_HHMMSS.log``。
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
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

from common.thread import split_tasks
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.repositories.cfdi_inspection import CFDIInspectionRepository
from database.repositories.cfdi_investigator import CFDIInvestigatorRepository
from database.types import DatabaseConfig
from database.utils import retry_on_database_lock

_PROJECT_ROOT = _TRIALS_SPIDER_ROOT

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-cfdi.db")
THREAD_COUNT = 10
BUSY_TIMEOUT_MS = 30000
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.3

ThreadResult = dict[str, int]
ProcessRangeFn = Callable[[int, int, int, int], ThreadResult]

_COMMIT_LOCK = Lock()
_error_log: ScriptErrorLog | None = None
_active_ctx: ExtractContext | None = None
_active_rows: list[tuple[str, str, str]] = []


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
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
        )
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


@dataclass(frozen=True)
class ExtractContext:
    """cfdi 子表提取脚本的写死运行参数。"""

    db_path: str
    thread_count: int = 10
    busy_timeout_ms: int = 30000
    db_max_retries: int = 5
    db_retry_delay: float = 0.3

    def db_config(self) -> DatabaseConfig:
        """构造数据库配置。"""
        return make_db_config(
            self.db_path,
            busy_timeout_ms=self.busy_timeout_ms,
            db_max_retries=self.db_max_retries,
            db_retry_delay=self.db_retry_delay,
        )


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


def run_json_sync_main(
    *,
    title: str,
    error_log: ScriptErrorLog,
    db_config: DatabaseConfig,
    thread_count: int,
    rows: list[tuple[str, str, str]],
    process_range: ProcessRangeFn,
    done_label: str = "同步机构",
    empty_hint: str = "  无待同步机构记录，请先运行 parse_all_html.py",
) -> int:
    """多线程从 cfdi_institution JSON 字段同步子表的通用入口。"""
    log_path = error_log.path
    print(f"\n{title}")
    print(f"  数据库: {db_config.database_path}")
    print(f"  线程: {thread_count}")
    if log_path is not None:
        print(f"  日志: {log_path}")

    init_db(db_config)
    create_tables()

    total_count = len(rows)
    if total_count <= 0:
        print(empty_hint)
        return 0
    print(f"  源机构: {total_count}")

    task_ranges = split_tasks(total_count, thread_count, start_index=0)
    results: list[ThreadResult] = []

    with ThreadPoolExecutor(max_workers=thread_count) as executor:
        futures: dict[Future[ThreadResult], int] = {
            executor.submit(process_range, start, end, idx + 1, idx + 1): idx
            for idx, (start, end) in enumerate(task_ranges)
        }
        for future in as_completed(futures):
            thread_idx = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                error_log.write(f"[线程崩溃] 线程{thread_idx + 1}", exc=exc)
                results.append({"inserted": 0, "skipped": 0, "error": 0})

    inserted = sum(r.get("inserted", 0) for r in results)
    skipped = sum(r.get("skipped", 0) for r in results)
    errors = sum(r.get("error", 0) for r in results)
    print(f"\n完成: {done_label}={inserted}, 跳过={skipped}, 失败={errors}, 源机构={total_count}")
    if errors > 0 and log_path is not None:
        print(f"  异常详情: {log_path}")
    return 0


def _bind_context(ctx: ExtractContext, rows: list[tuple[str, str, str]]) -> None:
    """绑定当前步骤的运行上下文与源数据。"""
    global _active_ctx, _active_rows
    _active_ctx = ctx
    _active_rows = rows


def run_inspection_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 1：从机构 JSON 同步监督检查到 ``cfdi_inspection``。"""
    global _error_log
    _error_log = error_log

    init_db(ctx.db_config())
    with get_session_local()() as session:
        rows = CFDIInspectionRepository(session).list_institutions_with_inspections()
    _bind_context(ctx, rows)

    return run_json_sync_main(
        title="cfdi_institution → cfdi_inspection（监督检查）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        rows=rows,
        process_range=_process_inspection_range,
        done_label="同步机构",
        empty_hint="  无含监督检查 JSON 的机构记录，请先运行 parse_all_html.py",
    )


def run_investigator_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 2：从机构 JSON 同步研究者到 ``cfdi_investigator``。"""
    global _error_log
    _error_log = error_log

    init_db(ctx.db_config())
    with get_session_local()() as session:
        rows = CFDIInvestigatorRepository(session).list_institutions_with_investigators()
    _bind_context(ctx, rows)

    return run_json_sync_main(
        title="cfdi_institution → cfdi_investigator（研究者）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        rows=rows,
        process_range=_process_investigator_range,
        done_label="同步机构",
        empty_hint="  无含研究者 JSON 的机构记录，请先运行 parse_all_html.py",
    )


ALL_STEPS: tuple[tuple[str, Any], ...] = (
    ("inspection", run_inspection_step),
    ("investigator", run_investigator_step),
)

_STEP_BY_NAME = {name: fn for name, fn in ALL_STEPS}


def _process_inspection_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理机构索引区间并写入监督检查子表。"""
    return _process_json_sync_range(
        start_index,
        end_index,
        process_id,
        position,
        repo_factory=CFDIInspectionRepository,
        step_label="监督检查",
        sync_desc="cfdi inspection sync",
    )


def _process_investigator_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理机构索引区间并写入研究者子表。"""
    return _process_json_sync_range(
        start_index,
        end_index,
        process_id,
        position,
        repo_factory=CFDIInvestigatorRepository,
        step_label="研究者",
        sync_desc="cfdi investigator sync",
    )


def _process_json_sync_range(
    start_index: int,
    end_index: int,
    process_id: int,
    position: int,
    *,
    repo_factory: type[CFDIInspectionRepository] | type[CFDIInvestigatorRepository],
    step_label: str,
    sync_desc: str,
) -> dict[str, int]:
    """按索引区间同步机构 JSON 到子表（与 worker 11/12 一致）。"""
    ctx = _active_ctx
    rows = _active_rows
    slice_rows = rows[start_index : end_index + 1]
    if not slice_rows:
        return {"inserted": 0, "skipped": 0, "error": 0}

    inserted = 0
    skipped = 0
    error = 0

    if ctx is None:
        return {"inserted": 0, "skipped": 0, "error": 1}

    init_db(ctx.db_config())
    pbar = create_tqdm(
        total=len(slice_rows),
        desc=f"{step_label}[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )

    with get_session_local()() as session:
        repo = repo_factory(session)
        for registration_number, institution_name, json_data in slice_rows:
            institution_name = (institution_name or "").strip()
            try:
                def _sync(
                    registration_number: str = registration_number,
                    institution_name: str = institution_name,
                    json_data: str = json_data,
                ) -> None:
                    repo.sync_from_json(registration_number, institution_name, json_data)

                run_locked_db_write(
                    _COMMIT_LOCK,
                    _sync,
                    max_retries=ctx.db_max_retries,
                    retry_delay=ctx.db_retry_delay,
                    desc=sync_desc,
                )
                inserted += 1
            except Exception as exc:
                error += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[{step_label}] 线程{process_id} registration_number={registration_number}",
                        exc=exc,
                    )
            pbar.update(1)

    pbar.close()
    return {"inserted": inserted, "skipped": skipped, "error": error}


def main() -> int:
    """按步骤依次从机构 JSON 字段同步子表。"""
    step_names = _resolve_step_names(sys.argv[1:])
    ctx = ExtractContext(
        db_path=DB_PATH,
        thread_count=THREAD_COUNT,
        busy_timeout_ms=BUSY_TIMEOUT_MS,
        db_max_retries=DB_MAX_RETRIES,
        db_retry_delay=DB_RETRY_DELAY,
    )
    error_log = ScriptErrorLog(_SCRIPT_DIR, "extract_all")
    log_path = error_log.setup()

    print("cfdi_institution 子表批量提取")
    print(f"  数据库: {DB_PATH}")
    print(f"  线程: {THREAD_COUNT}")
    print(f"  步骤: {', '.join(step_names)}")
    print(f"  日志: {log_path}")

    for idx, step_name in enumerate(step_names, start=1):
        step_fn = _STEP_BY_NAME[step_name]
        print(f"\n{'=' * 60}")
        print(f"步骤 {idx}/{len(step_names)}: {step_name}")
        rc = step_fn(ctx, error_log)
        if rc != 0:
            return rc

    print(f"\n{'=' * 60}")
    print("全部步骤完成")
    return 0


def _resolve_step_names(argv: list[str]) -> list[str]:
    """解析要运行的步骤名列表。"""
    if not argv:
        return [name for name, _ in ALL_STEPS]
    unknown = [name for name in argv if name not in _STEP_BY_NAME]
    if unknown:
        valid = ", ".join(_STEP_BY_NAME)
        print(f"错误: 未知步骤 {unknown}，可选: {valid}", file=sys.stderr)
        raise SystemExit(2)
    order = [name for name, _ in ALL_STEPS]
    return [name for name in order if name in argv]


if __name__ == "__main__":
    raise SystemExit(main())

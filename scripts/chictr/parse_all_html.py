"""临时脚本：解析本地 ChiCTR HTML 并写入 ctr 相关表。

用法::

    python scripts/chictr/parse_all_html.py

所有参数写死在下方配置区，不读 config.ini。

处理步骤：
1. 扫描 ``HTML_ROOT`` 下各文件夹中的 HTML，按文件名日期 ``YYYY_MM_DD`` 区分最新/历史版本。
2. 最新版本 → ``ctr_trial``、``ctr_trial_detail``（逻辑同 worker 3_parser + 主表字段补全）。
3. 历史版本 → ``ctr_trial_change``、``ctr_trial_change_detail``（逻辑同 worker 9_change_scraper + 11_change_parser）。

异常写入 ``logs/parse_all_html_YYYYMMDD_HHMMSS.log``。
"""

from __future__ import annotations

import logging
import sys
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

_PROJECT_ROOT = _TRIALS_SPIDER_ROOT

from sqlalchemy.orm import Session

from apps.chictr.utils.file import extract_history_version_date, extract_registration_number
from apps.chictr.utils.parser_details import parse_from_html
from apps.chictr.utils.parser_history import parse_history_detail_html
from common.thread import split_tasks
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.repositories.ctr_trial import CTRTrialRepository
from database.repositories.ctr_trial_change import CTRTrialChangeRepository
from database.repositories.ctr_trial_change_detail import CTRTrialChangeDetailRepository
from database.repositories.ctr_trial_detail import CTRTrialDetailRepository
from database.types import DatabaseConfig
from database.utils import retry_on_database_lock

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-ctr.db")
HTML_ROOT = r"D:\中国临床试验注册中心"
FILE_ENCODING = "utf-8"
THREAD_COUNT = 10
BATCH_SIZE = 100
BUSY_TIMEOUT_MS = 30000

_COMMIT_LOCK = Lock()
_error_log: ScriptErrorLog | None = None


@dataclass(frozen=True)
class LatestHtmlItem:
    """文件夹内最新版本 HTML，写入 ctr_trial / ctr_trial_detail。"""

    path: Path
    registration_number: str
    version_date: str | None


@dataclass(frozen=True)
class HistoryHtmlItem:
    """文件夹内历史版本 HTML，写入 ctr_trial_change / ctr_trial_change_detail。"""

    path: Path
    registration_number: str
    version_date: str | None


def _version_sort_key(version_date: str | None) -> tuple[int, int, int]:
    """将 ``YYYY-MM-DD`` 转为可排序元组；无法解析时视为最早版本。"""
    if not version_date:
        return (0, 0, 0)
    try:
        dt = datetime.strptime(version_date, "%Y-%m-%d")
    except ValueError:
        return (0, 0, 0)
    return (dt.year, dt.month, dt.day)


def scan_trial_html_groups(html_root: Path) -> tuple[list[LatestHtmlItem], list[HistoryHtmlItem]]:
    """递归扫描根目录，按父文件夹分组并区分最新/历史 HTML。"""
    by_folder: dict[Path, list[Path]] = {}
    for html_path in html_root.rglob("*.html"):
        if html_path.is_file():
            by_folder.setdefault(html_path.parent, []).append(html_path)

    latest_items: list[LatestHtmlItem] = []
    history_items: list[HistoryHtmlItem] = []

    for files in by_folder.values():
        ranked: list[tuple[tuple[int, int, int], str, Path, str, str | None]] = []
        for file_path in files:
            reg = extract_registration_number(file_path.name)
            if not reg:
                continue
            version_date = extract_history_version_date(file_path.name)
            ranked.append(
                (_version_sort_key(version_date), file_path.name, file_path, reg, version_date)
            )
        if not ranked:
            continue

        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        _sort_key, _name, latest_path, latest_reg, latest_date = ranked[0]
        latest_items.append(LatestHtmlItem(latest_path, latest_reg, latest_date))

        for _sk, _fn, hist_path, hist_reg, hist_date in ranked[1:]:
            history_items.append(HistoryHtmlItem(hist_path, hist_reg, hist_date))

    latest_items.sort(key=lambda item: item.path.name)
    history_items.sort(key=lambda item: item.path.name)
    return latest_items, history_items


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
        """线程安全写入一条异常摘要（不记录完整堆栈）。"""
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


def commit_session(
    session: Session,
    *,
    lock: Lock,
    max_retries: int = 5,
    retry_delay: float = 0.3,
) -> None:
    """在写锁内提交 session，遇 database locked 时重试。"""

    def _commit() -> None:
        with lock:
            session.commit()

    retry_on_database_lock(
        _commit,
        desc="chictr parse commit",
        max_retries=max_retries,
        retry_delay=retry_delay,
    )


def main() -> int:
    """脚本入口：分步骤解析本地 HTML 并写入数据库。

    Returns:
        进程退出码；HTML 根目录不存在时返回 1，否则 0。
    """
    global _error_log

    html_root = Path(HTML_ROOT)
    if not html_root.is_dir():
        print(f"错误: 目录不存在: {HTML_ROOT}")
        return 1

    # region 1. 扫描并分类 HTML 文件
    latest_items, history_items = scan_trial_html_groups(html_root)
    if not latest_items and not history_items:
        print(f"目录 {HTML_ROOT} 下无有效 HTML 文件（需 YYYY_MM_DD_登记号.html 命名）")
        return 0
    # endregion

    # region 2. 初始化日志与数据库
    _error_log = ScriptErrorLog(_SCRIPT_DIR, "parse_all_html")
    log_path = _error_log.setup()
    db_config = make_db_config(DB_PATH, busy_timeout_ms=BUSY_TIMEOUT_MS)

    print("ChiCTR 本地 HTML 解析入库")
    print(f"  HTML 根目录: {HTML_ROOT}")
    print(f"  数据库: {DB_PATH}")
    print(f"  线程: {THREAD_COUNT}")
    print(f"  批量提交: {BATCH_SIZE}")
    print(f"  最新版本文件: {len(latest_items)}")
    print(f"  历史版本文件: {len(history_items)}")
    print(f"  日志: {log_path}")

    init_db(db_config)
    create_tables()
    # endregion

    # region 3. 步骤一：最新版本 → ctr_trial / ctr_trial_detail
    print(f"\n{'=' * 60}")
    print("步骤 1/2: 最新版本 → ctr_trial、ctr_trial_detail")
    latest_stats = _run_latest_step(latest_items, db_config)
    print(
        f"完成: 试验主表={latest_stats['trial_written']}, "
        f"详情={latest_stats['detail_written']}, 失败={latest_stats['error']}"
    )
    # endregion

    # region 4. 步骤二：历史版本 → ctr_trial_change / ctr_trial_change_detail
    print(f"\n{'=' * 60}")
    print("步骤 2/2: 历史版本 → ctr_trial_change、ctr_trial_change_detail")
    if not history_items:
        print("  无历史版本文件，跳过")
        history_stats = {"change_written": 0, "detail_written": 0, "error": 0}
    else:
        history_stats = _run_history_step(history_items, db_config)
        print(
            f"完成: 变更记录={history_stats['change_written']}, "
            f"变更详情={history_stats['detail_written']}, 失败={history_stats['error']}"
        )
    # endregion

    print(f"\n{'=' * 60}")
    print("全部步骤完成")
    total_errors = latest_stats["error"] + history_stats["error"]
    if total_errors > 0 and log_path is not None:
        print(f"  异常详情: {log_path}")
    return 0


def _run_latest_step(items: list[LatestHtmlItem], db_config) -> dict[str, int]:
    """多线程处理最新版本 HTML 列表。"""
    if not items:
        return {"trial_written": 0, "detail_written": 0, "error": 0}

    task_ranges = split_tasks(len(items), THREAD_COUNT, start_index=0)
    results: list[dict[str, int]] = []

    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        futures: dict[Future[dict[str, int]], int] = {
            executor.submit(_process_latest_range, items, start, end, idx + 1, idx + 1): idx
            for idx, (start, end) in enumerate(task_ranges)
        }
        for future in as_completed(futures):
            thread_idx = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                if _error_log is not None:
                    _error_log.write(f"[最新版本线程崩溃] 线程{thread_idx + 1}", exc=exc)
                results.append({"trial_written": 0, "detail_written": 0, "error": 0})

    return {
        "trial_written": sum(r.get("trial_written", 0) for r in results),
        "detail_written": sum(r.get("detail_written", 0) for r in results),
        "error": sum(r.get("error", 0) for r in results),
    }


def _run_history_step(items: list[HistoryHtmlItem], db_config) -> dict[str, int]:
    """多线程处理历史版本 HTML 列表。"""
    task_ranges = split_tasks(len(items), THREAD_COUNT, start_index=0)
    results: list[dict[str, int]] = []

    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        futures: dict[Future[dict[str, int]], int] = {
            executor.submit(_process_history_range, items, start, end, idx + 1, idx + 1): idx
            for idx, (start, end) in enumerate(task_ranges)
        }
        for future in as_completed(futures):
            thread_idx = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                if _error_log is not None:
                    _error_log.write(f"[历史版本线程崩溃] 线程{thread_idx + 1}", exc=exc)
                results.append({"change_written": 0, "detail_written": 0, "error": 0})

    return {
        "change_written": sum(r.get("change_written", 0) for r in results),
        "detail_written": sum(r.get("detail_written", 0) for r in results),
        "error": sum(r.get("error", 0) for r in results),
    }


def _process_latest_range(
    items: list[LatestHtmlItem],
    start_index: int,
    end_index: int,
    process_id: int,
    position: int,
) -> dict[str, int]:
    """解析最新版本 HTML 并批量写入主表与详情表。"""
    slice_items = items[start_index : end_index + 1]
    pbar = create_tqdm(
        total=len(slice_items),
        desc=f"最新[{start_index}-{end_index}]",
        unit="文件",
        position=position,
    )
    trial_written = 0
    detail_written = 0
    error_count = 0

    db_config = make_db_config(DB_PATH, busy_timeout_ms=BUSY_TIMEOUT_MS)
    init_db(db_config)

    trial_batch: list[dict[str, Any]] = []
    detail_batch: list[dict[str, Any]] = []

    with get_session_local()() as session:
        trial_repo = CTRTrialRepository(session)
        detail_repo = CTRTrialDetailRepository(session)

        for item in slice_items:
            try:
                content = item.path.read_text(encoding=FILE_ENCODING)
                detail = parse_from_html(content)
                reg = (detail.get("registration_number") or item.registration_number or "").strip()
                if not reg:
                    error_count += 1
                    pbar.update(1)
                    continue

                detail["registration_number"] = reg
                if item.version_date and not detail.get("last_refreshed_date"):
                    detail["last_refreshed_date"] = item.version_date

                trial_batch.append(_detail_to_trial_row(detail))
                detail_batch.append(detail)

                if len(detail_batch) >= BATCH_SIZE:
                    tw, dw, err = _flush_latest_batch(
                        session, trial_repo, detail_repo, trial_batch, detail_batch
                    )
                    trial_written += tw
                    detail_written += dw
                    error_count += err
                    trial_batch = []
                    detail_batch = []
            except Exception as exc:
                error_count += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[最新版本] 线程{process_id} 文件={item.path.name}",
                        exc=exc,
                    )
            pbar.update(1)

        if detail_batch:
            tw, dw, err = _flush_latest_batch(
                session, trial_repo, detail_repo, trial_batch, detail_batch
            )
            trial_written += tw
            detail_written += dw
            error_count += err

    pbar.close()
    return {
        "trial_written": trial_written,
        "detail_written": detail_written,
        "error": error_count,
    }


def _flush_latest_batch(
    session,
    trial_repo: CTRTrialRepository,
    detail_repo: CTRTrialDetailRepository,
    trial_batch: list[dict[str, Any]],
    detail_batch: list[dict[str, Any]],
) -> tuple[int, int, int]:
    """提交一批主表与详情表记录（同一 session 内先 upsert 主表再 upsert 详情）。"""
    trial_written = 0
    detail_written = 0
    skipped = 0
    try:
        if trial_batch:
            trial_written, _ = trial_repo.batch_upsert(
                trial_batch,
                ["registration_number"],
                commit=False,
            )
        if detail_batch:
            detail_written, skipped = detail_repo.batch_insert_or_replace(detail_batch)
        elif trial_batch:
            commit_session(session, lock=_COMMIT_LOCK)
    except Exception as exc:
        session.rollback()
        if _error_log is not None:
            _error_log.write("[最新版本批次写入失败]", exc=exc)
        return 0, 0, len(detail_batch) + len(trial_batch)
    return trial_written, detail_written, skipped


def _process_history_range(
    items: list[HistoryHtmlItem],
    start_index: int,
    end_index: int,
    process_id: int,
    position: int,
) -> dict[str, int]:
    """解析历史版本 HTML 并写入变更主表与变更详情表。"""
    slice_items = items[start_index : end_index + 1]
    pbar = create_tqdm(
        total=len(slice_items),
        desc=f"历史[{start_index}-{end_index}]",
        unit="文件",
        position=position,
    )
    change_written = 0
    detail_written = 0
    error_count = 0
    detail_batch: list[dict[str, Any]] = []

    db_config = make_db_config(DB_PATH, busy_timeout_ms=BUSY_TIMEOUT_MS)
    init_db(db_config)

    with get_session_local()() as session:
        change_repo = CTRTrialChangeRepository(session)
        detail_repo = CTRTrialChangeDetailRepository(session)

        for item in slice_items:
            try:
                content = item.path.read_text(encoding=FILE_ENCODING)
                data = parse_history_detail_html(content) or {}
                reg = (
                    extract_registration_number(item.path.name)
                    or (data.get("registration_number") or "")
                ).strip()
                version_time = (
                    item.version_date
                    or extract_history_version_date(item.path.name)
                    or (data.get("last_refreshed_date") or "")
                ).strip()
                if not reg:
                    error_count += 1
                    pbar.update(1)
                    continue

                data["registration_number"] = reg
                if version_time:
                    data["last_refreshed_date"] = version_time

                if version_time and change_repo.insert(
                    reg,
                    version_time,
                    file_url=str(item.path),
                    is_download=1,
                ):
                    change_written += 1

                detail_batch.append(data)
                if len(detail_batch) >= BATCH_SIZE:
                    written, skip_n = detail_repo.batch_insert_or_replace(detail_batch)
                    detail_written += written
                    error_count += skip_n
                    detail_batch = []
                    commit_session(session, lock=_COMMIT_LOCK)
            except Exception as exc:
                session.rollback()
                error_count += 1
                detail_batch = []
                if _error_log is not None:
                    _error_log.write(
                        f"[历史版本] 线程{process_id} 文件={item.path.name}",
                        exc=exc,
                    )
            pbar.update(1)

        if detail_batch:
            try:
                written, skip_n = detail_repo.batch_insert_or_replace(detail_batch)
                detail_written += written
                error_count += skip_n
                commit_session(session, lock=_COMMIT_LOCK)
            except Exception as exc:
                session.rollback()
                error_count += len(detail_batch)
                if _error_log is not None:
                    _error_log.write(f"[历史版本批次] 线程{process_id}", exc=exc)

    pbar.close()
    return {
        "change_written": change_written,
        "detail_written": detail_written,
        "error": error_count,
    }


def _detail_to_trial_row(detail: dict[str, Any]) -> dict[str, Any]:
    """从详情解析结果构造 ctr_trial 主表行。"""
    reg = (detail.get("registration_number") or "").strip()
    research_title = (detail.get("public_title") or detail.get("scientific_title") or "").strip()
    institution = (
        detail.get("applicant_institution") or detail.get("leader_affiliation") or ""
    ).strip()
    research_type = (detail.get("study_type") or "").strip()
    return {
        "registration_number": reg,
        "research_title": research_title or None,
        "institution": institution or None,
        "research_type": research_type or None,
        "registration_time": detail.get("registration_date"),
        "is_download": 1,
    }


if __name__ == "__main__":
    raise SystemExit(main())

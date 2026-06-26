"""临时脚本：解析本地 HTML 文件并写入 cde_trial 表。

用法::

    python scripts/cde_trial/parse_all_html.py

所有参数写死在下方配置区，不读 config.ini。
解析/入库异常写入 ``logs/parse_all_html_YYYYMMDD_HHMMSS.log``。
"""

from __future__ import annotations

import logging
import sys
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from threading import Lock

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

from loguru import logger as _read_logger
from sqlalchemy.orm import Session

from apps.cde_trial.utils.page import parse_from_html
from common.file import get_html_files, read_files_batch
from common.thread import split_tasks
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.types import DatabaseConfig

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-cde-trial.db")
HTML_DIR = r"D:\药物临床试验登记与信息公示平台\all"
FILE_ENCODING = "utf-8"
THREAD_COUNT = 10
DB_BATCH_SIZE = 100
FILE_BATCH_SIZE = 100
BUSY_TIMEOUT_MS = 30000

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


def main() -> int:
    """脚本入口：多线程解析 HTML 并 upsert 到 cde_trial。

    处理流程：
    1. 扫描 ``HTML_DIR`` 下 HTML 文件并划分线程区间。
    2. 初始化数据库与异常日志。
    3. 线程池调用 ``_process_range``，汇总入库成功/失败数。

    Returns:
        进程退出码；目录不存在时返回 1，否则 0。
    """
    global _error_log

    # region 1. 校验 HTML 目录与文件列表
    html_dir = Path(HTML_DIR)
    if not html_dir.is_dir():
        print(f"错误: 目录不存在: {HTML_DIR}")
        return 1

    html_files = get_html_files(html_dir) or []
    total_count = len(html_files)
    if total_count == 0:
        print(f"目录 {HTML_DIR} 下无 HTML 文件")
        return 0
    # endregion

    # region 2. 初始化日志与数据库
    _error_log = ScriptErrorLog(_SCRIPT_DIR, "parse_all_html")
    log_path = _error_log.setup()
    _error_log.write(f"[开始] HTML_DIR={HTML_DIR} DB_PATH={DB_PATH} 线程数={THREAD_COUNT} 待处理={total_count}")

    print(f"待处理文件数: {total_count}")
    print(f"线程数: {THREAD_COUNT}")
    print(f"数据库路径: {DB_PATH}")
    print(f"异常日志: {log_path}")

    db_cfg = make_db_config(DB_PATH, busy_timeout_ms=BUSY_TIMEOUT_MS)
    init_db(db_cfg)
    create_tables()  # 确保 spider-cde-trial.db 中 cde_trial 表存在
    # endregion

    # region 3. 多线程解析入库
    file_list = sorted(html_files, key=lambda f: f.name)
    task_ranges = split_tasks(total_count, THREAD_COUNT, start_index=0)
    print(f"任务区间数: {len(task_ranges)}")

    results: list[dict[str, int]] = []
    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        futures: dict[Future[dict[str, int]], int] = {executor.submit(_process_range, file_list, start, end, idx + 1, idx + 1): idx for idx, (start, end) in enumerate(task_ranges)}
        for future in as_completed(futures):
            thread_idx = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                if _error_log is not None:
                    _error_log.write(f"[线程崩溃] 线程{thread_idx + 1}", exc=exc)
                print(f"  线程{thread_idx + 1} 异常，详见日志: {log_path}")
                results.append({"inserted": 0, "skipped": 0, "error": 0})
    # endregion

    # region 4. 汇总
    total_inserted = sum(r["inserted"] for r in results)
    total_errors = sum(r["error"] for r in results)
    if _error_log is not None:
        _error_log.write(f"[完成] 入库成功={total_inserted} 失败={total_errors} 总计={total_count}")
    print(f"\n完成: 入库成功={total_inserted}, 失败={total_errors}, 总计={total_count}")
    if total_count > 0:
        print(f"成功率: {total_inserted / total_count * 100:.2f}%")
    if total_errors > 0:
        print(f"异常详情见: {log_path}")
    # endregion

    return 0


def _process_range(
    file_list: list[Path],
    start_index: int,
    end_index: int,
    process_id: int,
    position: int,
) -> dict[str, int]:
    """处理分配给本线程的 HTML 文件区间。

    处理流程：
    1. 按 ``FILE_BATCH_SIZE`` 批量读文件。
    2. ``parse_from_html`` 解析后缓冲，满 ``DB_BATCH_SIZE`` 批量 upsert。
    3. 读/解析/入库异常写入日志。

    Args:
        file_list: 全量 HTML 路径列表（已排序）。
        start_index: 本线程起始文件索引（含）。
        end_index: 本线程结束文件索引（含）。
        process_id: 线程编号。
        position: tqdm 行号。

    Returns:
        ``{"inserted": 入库条数, "skipped": 0, "error": 失败文件数}``。
    """
    total_files = end_index - start_index + 1
    pbar = create_tqdm(
        total=total_files,
        desc=f"线程{process_id}[{start_index}-{end_index}]",
        unit="文件",
        position=position,
    )
    inserted_count = 0
    error_count = 0
    batch_buffer: list[dict] = []

    try:
        with get_session_local()() as session:
            repo = CDETrialRepository(session)
            current = start_index
            while current <= end_index and current < len(file_list):
                # region 批量读文件
                file_batch_end = min(current + FILE_BATCH_SIZE - 1, end_index, len(file_list) - 1)
                file_batch_paths = [file_list[i] for i in range(current, file_batch_end + 1)]
                read_result = read_files_batch(file_batch_paths, FILE_ENCODING, _read_logger, process_id)
                # endregion

                for file in file_batch_paths:
                    if file not in read_result:
                        error_count += 1
                        if _error_log is not None:
                            _error_log.write(f"[文件读取失败] 线程{process_id} 文件={file}")
                        pbar.update(1)
                        continue

                    html_content = read_result[file]
                    try:
                        parsed_data = parse_from_html(html_content)
                        registration_number = (parsed_data.get("registration_number") or "").strip()
                        if not registration_number:
                            error_count += 1
                            if _error_log is not None:
                                _error_log.write(f"[缺少登记号] 线程{process_id} 文件={file}")
                            pbar.update(1)
                            continue
                        parsed_data["registration_number"] = registration_number
                        parsed_data["is_parsed"] = 1
                        batch_buffer.append(parsed_data)
                        if len(batch_buffer) >= DB_BATCH_SIZE:
                            ins, err = _flush_batch(session, repo, batch_buffer, process_id)
                            inserted_count += ins
                            error_count += err
                    except Exception as e:
                        error_count += 1
                        if _error_log is not None:
                            _error_log.write(f"[解析异常] 线程{process_id} 文件={file}", exc=e)
                    finally:
                        pbar.update(1)

                current = file_batch_end + 1

            if batch_buffer:
                ins, err = _flush_batch(session, repo, batch_buffer, process_id)
                inserted_count += ins
                error_count += err
    except Exception as e:
        if _error_log is not None:
            _error_log.write(f"[线程异常] 线程{process_id} 区间=[{start_index}-{end_index}]", exc=e)
        raise
    finally:
        pbar.close()

    return {"inserted": inserted_count, "skipped": 0, "error": error_count}


def _flush_batch(
    session: Session,
    repo: CDETrialRepository,
    batch_buffer: list[dict],
    process_id: int,
) -> tuple[int, int]:
    """提交缓冲区中的解析结果，失败时 rollback。

    Args:
        session: 当前线程数据库会话。
        repo: cde_trial 仓储。
        batch_buffer: 待入库 dict 列表（成功后清空）。
        process_id: 线程编号。

    Returns:
        ``(入库成功条数, 失败条数)``。
    """
    if not batch_buffer:
        return 0, 0
    batch_size = len(batch_buffer)
    reg_summary = _format_reg_numbers(batch_buffer)
    try:
        repo.upsert_batch(batch_buffer)
        batch_buffer.clear()
        return batch_size, 0
    except Exception as e:
        session.rollback()
        if _error_log is not None:
            _error_log.write(
                f"[批量入库异常] 线程{process_id} 共{batch_size}条 登记号={reg_summary}",
                exc=e,
            )
        batch_buffer.clear()
        return 0, batch_size


def _format_reg_numbers(batch: list[dict], *, limit: int = 20) -> str:
    """格式化批次登记号列表供日志展示。

    Args:
        batch: 待入库记录列表。
        limit: 最多展示的登记号个数。

    Returns:
        逗号分隔的登记号字符串。
    """
    numbers = [(item.get("registration_number") or "").strip() for item in batch]
    numbers = [n for n in numbers if n]
    if not numbers:
        return "(无登记号)"
    head = ", ".join(numbers[:limit])
    if len(numbers) > limit:
        return f"{head} ... 共{len(numbers)}条"
    return head


if __name__ == "__main__":
    raise SystemExit(main())

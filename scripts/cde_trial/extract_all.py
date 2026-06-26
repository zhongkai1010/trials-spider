"""临时脚本：从 cde_trial 按步骤提取全部子表。

用法::

    python scripts/cde_trial/extract_all.py
    python scripts/cde_trial/extract_all.py institution drug statistic

步骤顺序（与 worker 5–10 一致）：
1. institution → cde_trial_institution
2. investigator → cde_trial_investigator
3. sponsor → cde_trial_sponsor
4. drug → cde_trial_drug
5. ethic → cde_trial_ethic
6. statistic → cde_trial_statistic（依赖前几步子表）

所有参数写死在下方配置区，不读 config.ini。
异常写入 ``logs/extract_all_YYYYMMDD_HHMMSS.log``。
"""

from __future__ import annotations

import importlib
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

from sqlalchemy.orm import Session

from apps.cde_trial.utils.extract import (
    extract_institutions,
    extract_investigators,
    extract_sponsors,
)
from apps.cde_trial.utils.test_drug_parse import (
    load_test_drug_items,
    parse_test_drug_name,
    parse_test_drug_usage,
)
from common.json_utils import loads_json_array_dict_items
from common.str_utils import val
from common.thread import split_tasks
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.repositories.cde_trial_drug import CDETrialDrugRepository
from database.repositories.cde_trial_ethic import CDETrialEthicRepository
from database.repositories.cde_trial_institution import CDETrialInstitutionRepository
from database.repositories.cde_trial_investigator import CDETrialInvestigatorRepository
from database.repositories.cde_trial_sponsor import CDETrialSponsorRepository
from database.repositories.cde_trial_statistic import CDETrialStatisticRepository
from database.types import DatabaseConfig
from database.utils import retry_on_database_lock

_StatisticsWorker = importlib.import_module(
    "apps.cde_trial.workers.10_statistics.run"
).StatisticsWorker

_PROJECT_ROOT = _TRIALS_SPIDER_ROOT

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-cde-trial.db")
THREAD_COUNT = 1
BATCH_SIZE = 100
BUSY_TIMEOUT_MS = 30000
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.3

_DRUG_COLUMNS = [
    "registration_number",
    "drug_name",
    "drug_type",
    "indication",
    "test_drug",
]
_ETHICS_COLUMNS = ["registration_number", "ethics_committee_info"]
_STATS_COLUMNS = [
    "registration_number",
    "test_drug",
    "control_drug",
    "drug_type",
    "target_enrollment_domestic",
    "target_enrollment_foreign",
    "target_enrollment",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
    "current_enrollment",
    "total_actual_enrollment_domestic",
    "total_actual_enrollment_foreign",
    "total_actual_enrollment",
    "first_consent_date_domestic",
    "first_consent_date_foreign",
    "first_enrollment_date_domestic",
    "first_enrollment_date_foreign",
    "completion_date_domestic",
    "completion_date_foreign",
    "participating_institutions_info",
    "principal_investigator_info",
    "trial_phase",
    "design_type",
    "randomization",
    "blinding",
    "trial_scope",
    "data_monitoring_committee",
    "insurance_for_subjects",
    "primary_endpoints",
    "secondary_endpoints",
    "inclusion_criteria",
    "exclusion_criteria",
    "gender",
    "age",
    "healthy_volunteers",
    "combined_medication",
    "trial_status",
    "clinical_trial_results_summary",
]

ThreadResult = dict[str, int]
ProcessRangeFn = Callable[[int, int, int, int], ThreadResult]

_COMMIT_LOCK = Lock()
_error_log: ScriptErrorLog | None = None
_active_ctx: ExtractContext | None = None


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


@dataclass(frozen=True)
class ExtractContext:
    """子表提取脚本的写死运行参数。"""

    db_path: str
    thread_count: int = 1
    batch_size: int = 100
    busy_timeout_ms: int = 30000
    db_max_retries: int = 5
    db_retry_delay: float = 0.3

    def db_config(self, *, with_retry: bool = False) -> DatabaseConfig:
        """构造数据库配置。"""
        if with_retry:
            return make_db_config(
                self.db_path,
                busy_timeout_ms=self.busy_timeout_ms,
                db_max_retries=self.db_max_retries,
                db_retry_delay=self.db_retry_delay,
            )
        return make_db_config(self.db_path, busy_timeout_ms=self.busy_timeout_ms)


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


def commit_if_batch_full(
    session: Session,
    commit_lock: Lock,
    trials_since_commit: int,
    batch_size: int,
    *,
    max_retries: int = 5,
    retry_delay: float = 0.3,
) -> int:
    """试验处理条数达到批量阈值时提交事务。"""
    if trials_since_commit < batch_size:
        return trials_since_commit

    def _commit() -> None:
        with commit_lock:
            session.commit()

    retry_on_database_lock(
        _commit,
        desc="extract batch commit",
        max_retries=max_retries,
        retry_delay=retry_delay,
    )
    return 0


def flush_remaining_commit(
    session: Session,
    commit_lock: Lock,
    trials_since_commit: int,
    *,
    max_retries: int = 5,
    retry_delay: float = 0.3,
) -> None:
    """提交尾部不足一批的未落库事务。"""
    if trials_since_commit <= 0:
        return

    def _commit() -> None:
        with commit_lock:
            session.commit()

    retry_on_database_lock(
        _commit,
        desc="extract final commit",
        max_retries=max_retries,
        retry_delay=retry_delay,
    )


def run_extract_main(
    *,
    title: str,
    error_log: ScriptErrorLog,
    db_config: DatabaseConfig,
    thread_count: int,
    process_range: ProcessRangeFn,
    done_label: str = "成功试验",
    empty_hint: str = "  无 is_parsed=1 记录，请先运行 parse_all_html.py",
) -> int:
    """多线程从 cde_trial 提取子表数据的通用入口。"""
    log_path = error_log.path
    print(f"\n{title}")
    print(f"  数据库: {db_config.database_path}")
    print(f"  线程: {thread_count}")
    if log_path is not None:
        print(f"  日志: {log_path}")

    init_db(db_config)
    create_tables()

    with get_session_local()() as session:
        total_count = CDETrialRepository(session).count_parsed()

    if total_count <= 0:
        print(empty_hint)
        return 0
    print(f"  源记录: {total_count}")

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
    errors = sum(r.get("error", 0) for r in results)
    print(f"\n完成: {done_label}={inserted}, 失败={errors}, 源记录={total_count}")
    if errors > 0 and log_path is not None:
        print(f"  异常详情: {log_path}")
    return 0


def bind_extract_context(ctx: ExtractContext) -> None:
    """绑定当前运行参数，供区间处理函数读取。"""
    global _active_ctx
    _active_ctx = ctx


def _ctx_db_path() -> str:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.db_path


def _ctx_busy_timeout() -> int:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.busy_timeout_ms


def _ctx_batch_size() -> int:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.batch_size


def _ethic_item_str(item: dict[str, Any], key: str) -> str | None:
    """从伦理 JSON 项读取字符串字段。"""
    v = item.get(key)
    if v is None:
        return None
    return val(str(v))


def run_institution_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 1：提取机构写入 ``cde_trial_institution``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="cde_trial → cde_trial_institution（机构）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_institution_range,
        done_label="成功试验",
    )


def run_investigator_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 2：提取研究者写入 ``cde_trial_investigator``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="cde_trial → cde_trial_investigator（研究者）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_investigator_range,
        done_label="成功试验",
    )


def run_sponsor_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 3：提取申办方写入 ``cde_trial_sponsor``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="cde_trial → cde_trial_sponsor（申办方）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_sponsor_range,
        done_label="成功试验",
    )


def run_drug_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 4：提取试验药物写入 ``cde_trial_drug``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="cde_trial → cde_trial_drug（试验药物）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_drug_range,
        done_label="写入药物行",
    )


def run_ethic_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 5：提取伦理委员会写入 ``cde_trial_ethic``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="cde_trial → cde_trial_ethic（伦理委员会）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_ethic_range,
        done_label="写入伦理行",
    )


def run_statistic_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 6：计算统计指标写入 ``cde_trial_statistic``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="cde_trial → cde_trial_statistic（统计指标）",
        error_log=error_log,
        db_config=ctx.db_config(with_retry=True),
        thread_count=ctx.thread_count,
        process_range=_process_statistic_range,
        done_label="成功试验",
    )


ALL_STEPS: tuple[tuple[str, Any], ...] = (
    ("institution", run_institution_step),
    ("investigator", run_investigator_step),
    ("sponsor", run_sponsor_step),
    ("drug", run_drug_step),
    ("ethic", run_ethic_step),
    ("statistic", run_statistic_step),
)

_STEP_BY_NAME = {name: fn for name, fn in ALL_STEPS}


def _process_institution_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理索引区间内的 cde_trial 记录并写入机构子表。"""
    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"机构[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    success_count = 0
    error_count = 0
    trials_since_commit = 0
    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))

    with get_session_local()() as session:
        trials_repo = CDETrialRepository(session)
        inst_repo = CDETrialInstitutionRepository(session)
        rows = trials_repo.fetch_parsed_range(start_index, total)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_count += 1
                pbar.update(1)
                continue
            try:
                for inst in extract_institutions(r):
                    inst_repo.upsert_record(**inst, commit=False)
                success_count += 1
                trials_since_commit += 1
                trials_since_commit = commit_if_batch_full(
                    session, _COMMIT_LOCK, trials_since_commit, _ctx_batch_size()
                )
            except Exception as e:
                session.rollback()
                trials_since_commit = 0
                error_count += 1
                if _error_log is not None:
                    _error_log.write(f"[机构] 线程{process_id} registration_number={reg}", exc=e)
            pbar.update(1)

        flush_remaining_commit(session, _COMMIT_LOCK, trials_since_commit)

    pbar.close()
    return {"inserted": success_count, "skipped": 0, "error": error_count}


def _process_investigator_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理索引区间内的 cde_trial 记录并写入研究者子表。"""
    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"研究者[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    success_count = 0
    error_count = 0
    trials_since_commit = 0
    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))

    with get_session_local()() as session:
        trials_repo = CDETrialRepository(session)
        inv_repo = CDETrialInvestigatorRepository(session)
        rows = trials_repo.fetch_parsed_range(start_index, total)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_count += 1
                pbar.update(1)
                continue
            try:
                for inv in extract_investigators(r):
                    inv_repo.upsert_record(**inv, commit=False)
                success_count += 1
                trials_since_commit += 1
                trials_since_commit = commit_if_batch_full(
                    session, _COMMIT_LOCK, trials_since_commit, _ctx_batch_size()
                )
            except Exception as e:
                session.rollback()
                trials_since_commit = 0
                error_count += 1
                if _error_log is not None:
                    _error_log.write(f"[研究者] 线程{process_id} registration_number={reg}", exc=e)
            pbar.update(1)

        flush_remaining_commit(session, _COMMIT_LOCK, trials_since_commit)

    pbar.close()
    return {"inserted": success_count, "skipped": 0, "error": error_count}


def _process_sponsor_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理索引区间内的 cde_trial 记录并写入申办方子表。"""
    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"申办方[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    success_count = 0
    error_count = 0
    trials_since_commit = 0
    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))

    with get_session_local()() as session:
        trials_repo = CDETrialRepository(session)
        spn_repo = CDETrialSponsorRepository(session)
        rows = trials_repo.fetch_parsed_range(start_index, total)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_count += 1
                pbar.update(1)
                continue
            try:
                for spon in extract_sponsors(r):
                    spn_repo.upsert_record(**spon, commit=False)
                success_count += 1
                trials_since_commit += 1
                trials_since_commit = commit_if_batch_full(
                    session, _COMMIT_LOCK, trials_since_commit, _ctx_batch_size()
                )
            except Exception as e:
                session.rollback()
                trials_since_commit = 0
                error_count += 1
                if _error_log is not None:
                    _error_log.write(f"[申办方] 线程{process_id} registration_number={reg}", exc=e)
            pbar.update(1)

        flush_remaining_commit(session, _COMMIT_LOCK, trials_since_commit)

    pbar.close()
    return {"inserted": success_count, "skipped": 0, "error": error_count}


def _process_drug_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理索引区间内的 cde_trial 记录并写入试验药子表。"""
    ctx = _active_ctx
    if ctx is None:
        raise RuntimeError("未调用 bind_extract_context")

    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"试验药[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    rows_upserted = 0
    error_trials = 0
    trials_since_commit = 0
    init_db(ctx.db_config())

    with get_session_local()() as session:
        trials_repo = CDETrialRepository(session)
        drug_repo = CDETrialDrugRepository(session)
        rows = trials_repo.fetch_parsed_range(start_index, total, columns=_DRUG_COLUMNS)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_trials += 1
                pbar.update(1)
                continue
            try:
                drug_name = val(r.get("drug_name"))
                drug_type = val(r.get("drug_type"))
                indication = val(r.get("indication"))
                for item in load_test_drug_items(r.get("test_drug")):
                    name_parts = parse_test_drug_name(item.get("name"))
                    usage_parts = parse_test_drug_usage(item.get("usage"))
                    drug_repo.upsert_record(
                        registration_number=reg,
                        drug_name=drug_name,
                        drug_type=drug_type,
                        indication=indication,
                        generic_name_cn=name_parts["generic_name_cn"],
                        generic_name_en=name_parts["generic_name_en"],
                        product_name=name_parts["product_name"],
                        dosage_form=usage_parts["dosage_form"],
                        specification=usage_parts["specification"],
                        dosage_usage=usage_parts["dosage_usage"],
                        treatment_duration=usage_parts["treatment_duration"],
                        commit=False,
                    )
                    rows_upserted += 1
                trials_since_commit += 1
                trials_since_commit = commit_if_batch_full(
                    session, _COMMIT_LOCK, trials_since_commit, ctx.batch_size
                )
            except Exception as e:
                error_trials += 1
                session.rollback()
                trials_since_commit = 0
                if _error_log is not None:
                    _error_log.write(f"[药物] 线程{process_id} registration_number={reg}", exc=e)
            pbar.update(1)

        flush_remaining_commit(session, _COMMIT_LOCK, trials_since_commit)

    pbar.close()
    return {"inserted": rows_upserted, "skipped": 0, "error": error_trials}


def _process_ethic_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理索引区间内的 cde_trial 记录并写入伦理子表。"""
    ctx = _active_ctx
    if ctx is None:
        raise RuntimeError("未调用 bind_extract_context")

    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"伦理[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    rows_upserted = 0
    error_trials = 0
    trials_since_commit = 0
    init_db(ctx.db_config())

    with get_session_local()() as session:
        trials_repo = CDETrialRepository(session)
        ethics_repo = CDETrialEthicRepository(session)
        rows = trials_repo.fetch_parsed_range(start_index, total, columns=_ETHICS_COLUMNS)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_trials += 1
                pbar.update(1)
                continue
            try:
                for item in loads_json_array_dict_items(r.get("ethics_committee_info")):
                    name = _ethic_item_str(item, "name")
                    if not name:
                        continue
                    ethics_repo.upsert_record(
                        registration_number=reg,
                        name=name,
                        review_conclusion=_ethic_item_str(item, "review_conclusion"),
                        approval_date=_ethic_item_str(item, "approval_date"),
                        commit=False,
                    )
                    rows_upserted += 1
                trials_since_commit += 1
                trials_since_commit = commit_if_batch_full(
                    session, _COMMIT_LOCK, trials_since_commit, ctx.batch_size
                )
            except Exception as e:
                session.rollback()
                trials_since_commit = 0
                error_trials += 1
                if _error_log is not None:
                    _error_log.write(f"[伦理] 线程{process_id} registration_number={reg}", exc=e)
            pbar.update(1)

        flush_remaining_commit(session, _COMMIT_LOCK, trials_since_commit)

    pbar.close()
    return {"inserted": rows_upserted, "skipped": 0, "error": error_trials}


def _process_statistic_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理索引区间内的 cde_trial 记录并写入统计子表。"""
    ctx = _active_ctx
    if ctx is None:
        raise RuntimeError("未调用 bind_extract_context")

    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"统计[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    success_trials = 0
    error_trials = 0
    trials_since_commit = 0
    init_db(ctx.db_config(with_retry=True))

    with get_session_local()() as session:
        trials_repo = CDETrialRepository(session)
        drug_repo = CDETrialDrugRepository(session)
        inst_repo = CDETrialInstitutionRepository(session)
        inv_repo = CDETrialInvestigatorRepository(session)
        eth_repo = CDETrialEthicRepository(session)
        stats_repo = CDETrialStatisticRepository(session)

        rows = trials_repo.fetch_parsed_range(start_index, total, columns=_STATS_COLUMNS)
        registration_numbers = [val(row.get("registration_number")) or "" for row in rows]
        drug_count_map = drug_repo.count_by_registration_numbers(registration_numbers)
        center_count_map = inst_repo.count_centers_by_registration_numbers(registration_numbers)
        pi_count_map = inv_repo.count_principal_by_registration_numbers(registration_numbers)
        approval_date_map = eth_repo.min_approval_date_by_registration_numbers(registration_numbers)

        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_trials += 1
                pbar.update(1)
                continue
            try:
                stats = _StatisticsWorker._compute_statistics(
                    r,
                    drug_count_map=drug_count_map,
                    center_count_map=center_count_map,
                    pi_count_map=pi_count_map,
                    approval_date_map=approval_date_map,
                )
                stats_repo.upsert_row(stats, commit=False)
                success_trials += 1
                trials_since_commit += 1
                if trials_since_commit >= ctx.batch_size:
                    _StatisticsWorker._commit_statistics_session(
                        session,
                        max_retries=ctx.db_max_retries,
                        retry_delay=ctx.db_retry_delay,
                    )
                    trials_since_commit = 0
            except Exception as e:
                error_trials += 1
                session.rollback()
                trials_since_commit = 0
                if _error_log is not None:
                    _error_log.write(f"[统计] 线程{process_id} registration_number={reg}", exc=e)
            pbar.update(1)

        if trials_since_commit > 0:
            _StatisticsWorker._commit_statistics_session(
                session,
                max_retries=ctx.db_max_retries,
                retry_delay=ctx.db_retry_delay,
            )

    pbar.close()
    return {"inserted": success_trials, "skipped": 0, "error": error_trials}


def main() -> int:
    """按步骤依次提取子表；可通过命令行参数指定要运行的步骤名。"""
    step_names = _resolve_step_names(sys.argv[1:])
    ctx = ExtractContext(
        db_path=DB_PATH,
        thread_count=THREAD_COUNT,
        batch_size=BATCH_SIZE,
        busy_timeout_ms=BUSY_TIMEOUT_MS,
        db_max_retries=DB_MAX_RETRIES,
        db_retry_delay=DB_RETRY_DELAY,
    )
    error_log = ScriptErrorLog(_SCRIPT_DIR, "extract_all")
    log_path = error_log.setup()

    print("cde_trial 子表批量提取")
    print(f"  数据库: {DB_PATH}")
    print(f"  线程: {THREAD_COUNT}")
    print(f"  批量提交: {BATCH_SIZE}")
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

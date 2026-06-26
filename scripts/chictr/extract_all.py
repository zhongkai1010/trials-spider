"""临时脚本：从 ctr_trial_change_detail 按步骤提取全部子表。

用法::

    python scripts/chictr/extract_all.py
    python scripts/chictr/extract_all.py institution disease

步骤顺序（与 worker 4–7 一致）：
1. institution → ctr_trial_institution
2. investigator → ctr_trial_investigator
3. ethic → ctr_trial_ethic
4. disease → ctr_trial_disease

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

from common.address import load_region_json
from common.address_region import parse_address_with_region_json
from common.address_types import RegionJson
from common.thread import split_tasks
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.repositories.ctr_trial_change_detail import CTRTrialChangeDetailRepository
from database.repositories.ctr_trial_disease import CTRTrialDiseaseRepository
from database.repositories.ctr_trial_ethic import CTRTrialEthicRepository
from database.repositories.ctr_trial_institution import CTRTrialInstitutionRepository
from database.repositories.ctr_trial_investigator import CTRTrialInvestigatorRepository
from database.types import DatabaseConfig
from database.utils import retry_on_database_lock

_InstitutionWorker = importlib.import_module("apps.chictr.workers.4_institution.run").InstitutionWorker

_PROJECT_ROOT = _TRIALS_SPIDER_ROOT

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-ctr.db")
ADDRESS_JSON_PATH = str(_PROJECT_ROOT.parent / "data" / "region_standard_flat" / "address.json")
THREAD_COUNT = 10
BUSY_TIMEOUT_MS = 30000
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.3

DEFAULT_COUNTRY = "中国"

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
    """chictr 子表提取脚本的写死运行参数。"""

    db_path: str
    thread_count: int = 10
    busy_timeout_ms: int = 30000
    db_max_retries: int = 5
    db_retry_delay: float = 0.3
    address_json_path: str = ""
    region_data: RegionJson | None = None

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
    desc: str = "extract db write",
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


def run_extract_main(
    *,
    title: str,
    error_log: ScriptErrorLog,
    db_config: DatabaseConfig,
    thread_count: int,
    process_range: ProcessRangeFn,
    done_label: str = "写入行",
    empty_hint: str = "  无 ctr_trial_change_detail 记录，请先运行 parse_all_html.py",
) -> int:
    """多线程从 ctr_trial_change_detail 提取子表数据的通用入口。"""
    log_path = error_log.path
    print(f"\n{title}")
    print(f"  数据库: {db_config.database_path}")
    print(f"  线程: {thread_count}")
    if log_path is not None:
        print(f"  日志: {log_path}")

    init_db(db_config)
    create_tables()

    with get_session_local()() as session:
        total_count = CTRTrialChangeDetailRepository(session).count_all()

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
    skipped = sum(r.get("skipped", 0) for r in results)
    errors = sum(r.get("error", 0) for r in results)
    print(f"\n完成: {done_label}={inserted}, 跳过={skipped}, 失败={errors}, 源记录={total_count}")
    if errors > 0 and log_path is not None:
        print(f"  异常详情: {log_path}")
    return 0


def bind_extract_context(ctx: ExtractContext) -> None:
    """绑定当前运行参数。"""
    global _active_ctx
    _active_ctx = ctx


def run_institution_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 1：从变更详情提取机构写入 ``ctr_trial_institution``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="ctr_trial_change_detail → ctr_trial_institution（机构）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_institution_range,
        done_label="写入机构行",
    )


def run_investigator_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 2：从变更详情提取研究者写入 ``ctr_trial_investigator``。"""
    global _error_log
    _error_log = error_log
    json_path = Path(ctx.address_json_path)
    if not json_path.is_file():
        print(f"错误: 地址 JSON 不存在: {json_path}")
        return 1
    region_data = load_region_json(json_path)
    bind_extract_context(
        ExtractContext(
            db_path=ctx.db_path,
            thread_count=ctx.thread_count,
            busy_timeout_ms=ctx.busy_timeout_ms,
            db_max_retries=ctx.db_max_retries,
            db_retry_delay=ctx.db_retry_delay,
            address_json_path=ctx.address_json_path,
            region_data=region_data,
        )
    )
    return run_extract_main(
        title="ctr_trial_change_detail → ctr_trial_investigator（研究者）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_investigator_range,
        done_label="写入研究者行",
    )


def run_ethic_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 3：从变更详情提取伦理委员会写入 ``ctr_trial_ethic``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="ctr_trial_change_detail → ctr_trial_ethic（伦理委员会）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_ethic_range,
        done_label="写入伦理行",
    )


def run_disease_step(ctx: ExtractContext, error_log: ScriptErrorLog) -> int:
    """步骤 4：从变更详情提取目标疾病写入 ``ctr_trial_disease``。"""
    global _error_log
    _error_log = error_log
    bind_extract_context(ctx)
    return run_extract_main(
        title="ctr_trial_change_detail → ctr_trial_disease（目标疾病）",
        error_log=error_log,
        db_config=ctx.db_config(),
        thread_count=ctx.thread_count,
        process_range=_process_disease_range,
        done_label="写入疾病行",
    )


ALL_STEPS: tuple[tuple[str, Any], ...] = (
    ("institution", run_institution_step),
    ("investigator", run_investigator_step),
    ("ethic", run_ethic_step),
    ("disease", run_disease_step),
)

_STEP_BY_NAME = {name: fn for name, fn in ALL_STEPS}


def _process_institution_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理变更详情区间并写入机构子表。"""
    limit = end_index - start_index + 1
    offset = start_index
    pbar = create_tqdm(
        total=limit,
        desc=f"机构[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    inserted = 0
    skipped = 0
    error = 0

    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))
    try:
        with get_session_local()() as read_session:
            rows = CTRTrialChangeDetailRepository(read_session).fetch_recruitment_range(limit, offset)
    except Exception as exc:
        if _error_log is not None:
            _error_log.write(f"[机构] 线程{process_id} 查询失败", exc=exc)
        pbar.close()
        return {"inserted": 0, "skipped": 0, "error": 1}

    with get_session_local()() as write_session:
        inst_repo = CTRTrialInstitutionRepository(write_session)
        for registration_number, recruitment_locations_raw in rows:
            registration_number = (registration_number or "").strip()
            if not registration_number:
                error += 1
                pbar.update(1)
                continue
            try:
                locations = _InstitutionWorker._parse_recruitment_locations_chinese(
                    recruitment_locations_raw
                )
                for idx, loc in enumerate(locations):
                    institution_name = loc.get("institution_hospital") or ""
                    if not institution_name:
                        continue
                    is_lead = 1 if idx == 0 else 0

                    def _insert(
                        institution_name: str = institution_name,
                        loc: dict[str, str] = loc,
                        is_lead: int = is_lead,
                    ) -> None:
                        ok = inst_repo.insert(
                            registration_number=registration_number,
                            institution_name=institution_name,
                            organization_level=loc.get("level") or "",
                            country=loc.get("country") or "",
                            province=loc.get("province") or "",
                            city=loc.get("city") or "",
                            district="",
                            address="",
                            is_lead_unit=is_lead,
                        )
                        nonlocal inserted, skipped
                        if ok:
                            inserted += 1
                        else:
                            skipped += 1

                    _run_locked_insert(_insert)
            except Exception as exc:
                error += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[机构] 线程{process_id} registration_number={registration_number}",
                        exc=exc,
                    )
            pbar.update(1)

    pbar.close()
    return {"inserted": inserted, "skipped": skipped, "error": error}


def _process_investigator_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理变更详情区间并写入研究者子表。"""
    limit = end_index - start_index + 1
    offset = start_index
    region_data = _ctx_region_data()
    pbar = create_tqdm(
        total=limit,
        desc=f"研究者[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    inserted = 0
    skipped = 0
    error = 0

    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))
    try:
        with get_session_local()() as read_session:
            rows = CTRTrialChangeDetailRepository(read_session).fetch_investigator_range(
                limit, offset
            )
    except Exception as exc:
        if _error_log is not None:
            _error_log.write(f"[研究者] 线程{process_id} 查询失败", exc=exc)
        pbar.close()
        return {"inserted": 0, "skipped": 0, "error": 1}

    with get_session_local()() as write_session:
        inv_repo = CTRTrialInvestigatorRepository(write_session)
        for row in rows:
            (
                registration_number,
                study_leader,
                study_leader_phone,
                study_leader_fax,
                study_leader_email,
                study_leader_address,
                leader_affiliation,
            ) = (c.strip() for c in row[:7])
            if not registration_number:
                error += 1
                pbar.update(1)
                continue
            try:
                province, city, district = parse_address_with_region_json(
                    study_leader_address or "",
                    region_data,
                )

                def _insert() -> None:
                    nonlocal inserted, skipped
                    ok = inv_repo.insert(
                        registration_number=registration_number,
                        institution_name=leader_affiliation,
                        investigator_name=study_leader,
                        phone=study_leader_phone,
                        fax=study_leader_fax,
                        email=study_leader_email,
                        country=DEFAULT_COUNTRY,
                        province=province or "",
                        city=city or "",
                        district=district or "",
                        address=study_leader_address or "",
                    )
                    if ok:
                        inserted += 1
                    else:
                        skipped += 1

                _run_locked_insert(_insert)
            except Exception as exc:
                error += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[研究者] 线程{process_id} registration_number={registration_number}",
                        exc=exc,
                    )
            pbar.update(1)

    pbar.close()
    return {"inserted": inserted, "skipped": skipped, "error": error}


def _process_ethic_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理变更详情区间并写入伦理子表。"""
    limit = end_index - start_index + 1
    offset = start_index
    pbar = create_tqdm(
        total=limit,
        desc=f"伦理[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    inserted = 0
    skipped = 0
    error = 0

    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))
    try:
        with get_session_local()() as read_session:
            rows = CTRTrialChangeDetailRepository(read_session).fetch_ethics_range(limit, offset)
    except Exception as exc:
        if _error_log is not None:
            _error_log.write(f"[伦理] 线程{process_id} 查询失败", exc=exc)
        pbar.close()
        return {"inserted": 0, "skipped": 0, "error": 1}

    with get_session_local()() as write_session:
        ethic_repo = CTRTrialEthicRepository(write_session)
        for row in rows:
            (
                registration_number,
                ethic_committee_name,
                ethic_committee_name_en,
                ethic_committee_approved,
                ethic_committee_approved_en,
                ethic_committee_no,
                ethic_committee_file,
                ethic_committee_approval_date,
                ethic_committee_contact_name,
                ethic_committee_contact_name_en,
                ethic_committee_contact_address,
                ethic_committee_contact_address_en,
                ethic_committee_contact_phone,
                ethic_committee_contact_email,
            ) = (c.strip() for c in row[:14])
            if not registration_number:
                error += 1
                pbar.update(1)
                continue
            try:
                if ethic_committee_name or ethic_committee_name_en:

                    def _insert() -> None:
                        nonlocal inserted, skipped
                        ok = ethic_repo.insert(
                            registration_number=registration_number,
                            ethic_committee_name=ethic_committee_name,
                            ethic_committee_name_en=ethic_committee_name_en,
                            ethic_committee_approved=ethic_committee_approved,
                            ethic_committee_approved_en=ethic_committee_approved_en,
                            ethic_committee_no=ethic_committee_no,
                            ethic_committee_file=ethic_committee_file,
                            ethic_committee_approval_date=ethic_committee_approval_date,
                            ethic_committee_contact_name=ethic_committee_contact_name,
                            ethic_committee_contact_name_en=ethic_committee_contact_name_en,
                            ethic_committee_contact_address=ethic_committee_contact_address,
                            ethic_committee_contact_address_en=ethic_committee_contact_address_en,
                            ethic_committee_contact_phone=ethic_committee_contact_phone,
                            ethic_committee_contact_email=ethic_committee_contact_email,
                        )
                        if ok:
                            inserted += 1
                        else:
                            skipped += 1

                    _run_locked_insert(_insert)
            except Exception as exc:
                error += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[伦理] 线程{process_id} registration_number={registration_number}",
                        exc=exc,
                    )
            pbar.update(1)

    pbar.close()
    return {"inserted": inserted, "skipped": skipped, "error": error}


def _process_disease_range(
    start_index: int, end_index: int, process_id: int, position: int
) -> dict[str, int]:
    """处理变更详情区间并写入目标疾病子表。"""
    limit = end_index - start_index + 1
    offset = start_index
    pbar = create_tqdm(
        total=limit,
        desc=f"疾病[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    inserted = 0
    skipped = 0
    error = 0

    init_db(make_db_config(_ctx_db_path(), busy_timeout_ms=_ctx_busy_timeout()))
    try:
        with get_session_local()() as read_session:
            rows = CTRTrialChangeDetailRepository(read_session).fetch_disease_range(limit, offset)
    except Exception as exc:
        if _error_log is not None:
            _error_log.write(f"[疾病] 线程{process_id} 查询失败", exc=exc)
        pbar.close()
        return {"inserted": 0, "skipped": 0, "error": 1}

    with get_session_local()() as write_session:
        disease_repo = CTRTrialDiseaseRepository(write_session)
        for row in rows:
            (
                registration_number,
                target_disease,
                target_disease_en,
                target_disease_code,
                target_disease_code_en,
            ) = (c.strip() for c in row[:5])
            if not registration_number:
                error += 1
                pbar.update(1)
                continue
            try:
                if target_disease or target_disease_en:

                    def _insert() -> None:
                        nonlocal inserted, skipped
                        ok = disease_repo.insert(
                            registration_number=registration_number,
                            target_disease=target_disease,
                            target_disease_en=target_disease_en,
                            target_disease_code=target_disease_code,
                            target_disease_code_en=target_disease_code_en,
                        )
                        if ok:
                            inserted += 1
                        else:
                            skipped += 1

                    _run_locked_insert(_insert)
            except Exception as exc:
                error += 1
                if _error_log is not None:
                    _error_log.write(
                        f"[疾病] 线程{process_id} registration_number={registration_number}",
                        exc=exc,
                    )
            pbar.update(1)

    pbar.close()
    return {"inserted": inserted, "skipped": skipped, "error": error}


def _run_locked_insert(op: Callable[[], None]) -> None:
    """在写锁内执行单条 insert（含 commit）。"""
    run_locked_db_write(
        _COMMIT_LOCK,
        op,
        max_retries=_ctx_db_max_retries(),
        retry_delay=_ctx_db_retry_delay(),
        desc="chictr extract insert",
    )


def _ctx_db_path() -> str:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.db_path


def _ctx_busy_timeout() -> int:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.busy_timeout_ms


def _ctx_db_max_retries() -> int:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.db_max_retries


def _ctx_db_retry_delay() -> float:
    if _active_ctx is None:
        raise RuntimeError("未调用 bind_extract_context")
    return _active_ctx.db_retry_delay


def _ctx_region_data() -> RegionJson:
    if _active_ctx is None or _active_ctx.region_data is None:
        raise RuntimeError("研究者步骤未加载 region_data")
    return _active_ctx.region_data


def main() -> int:
    """按步骤依次从变更详情提取子表。"""
    step_names = _resolve_step_names(sys.argv[1:])
    ctx = ExtractContext(
        db_path=DB_PATH,
        thread_count=THREAD_COUNT,
        busy_timeout_ms=BUSY_TIMEOUT_MS,
        db_max_retries=DB_MAX_RETRIES,
        db_retry_delay=DB_RETRY_DELAY,
        address_json_path=ADDRESS_JSON_PATH,
    )
    error_log = ScriptErrorLog(_SCRIPT_DIR, "extract_all")
    log_path = error_log.setup()

    print("ctr_trial_change_detail 子表批量提取")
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

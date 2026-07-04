"""临时脚本：对比 save_dir 下相邻日期 zip 快照并写入 cfdi_institution_change。

用法::

    python scripts/cfdi/compare_all_snapshots.py

每次运行扫描 ``SAVE_DIR`` 下全部 ``YYYYMMDD.zip``，按日期降序生成相邻日期对并逐对比对；
不读 config.ini，不维护 status 跳过记录。写库逻辑与 worker ``6_change`` 一致。
异常写入 ``logs/compare_all_snapshots_YYYYMMDD_HHMMSS.log``。
"""

from __future__ import annotations

import logging
import re
import shutil
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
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

from apps.cfdi.utils.page import parse_from_html
from common.file import get_file_content
from common.tqdm import create_tqdm
from database import create_tables, get_session_local, init_db
from database.repositories.cfdi_institution_change import CFDIInstitutionChangeRepository
from database.types import DatabaseConfig

_PROJECT_ROOT = _TRIALS_SPIDER_ROOT

# ============================================================================
# 配置（写死）
# ============================================================================
SAVE_DIR = r"D:\药物和医疗器械临床试验机构备案系统"
DB_PATH = str(_PROJECT_ROOT.parent / "data" / "spider-cfdi.db")
FILE_ENCODING = "utf-8"
THREAD_COUNT = 5
BATCH_SIZE = 50
BUSY_TIMEOUT_MS = 30000
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.3

_COMPARE_ZIP_DATE_STEM_PATTERN = re.compile(r"^\d{8}$")

# 与 worker 6_change 一致
_COMPARE_FIELDS = [
    "institution_name",
    "institution_level",
    "address",
    "other_address",
    "contact_person",
    "contact_info",
    "first_registration_time",
    "registration_time",
    "registration_status",
    "registered_specialty_and_principal_investigator",
    "supervision_inspection_info",
]

_error_log: ScriptErrorLog | None = None


class ScriptErrorLog:
    """线程安全的文件异常日志。"""

    def __init__(self, script_dir: Path, log_prefix: str) -> None:
        self._script_dir = script_dir
        self._log_prefix = log_prefix
        self._path: Path | None = None
        self._logger: logging.Logger | None = None

    def setup(self) -> Path:
        """创建带时间戳的日志文件并返回路径。"""
        from datetime import datetime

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
        """写入一条异常摘要。"""
        if self._logger is None:
            return
        if exc is not None:
            message = f"{message} | {type(exc).__name__}: {exc}"
        self._logger.error(message)


@dataclass(frozen=True)
class CompareContext:
    """脚本运行上下文。"""

    save_dir: Path
    db_config: DatabaseConfig
    thread_count: int
    batch_size: int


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


def list_date_zip_stems_descending(save_dir: Path) -> list[str]:
    """列出 save_dir 下 ``YYYYMMDD.zip`` 的 stem，按日期降序。"""
    if not save_dir.is_dir():
        return []
    stems: list[str] = []
    for path in save_dir.glob("*.zip"):
        if not path.is_file():
            continue
        stem = path.stem
        if not _COMPARE_ZIP_DATE_STEM_PATTERN.match(stem):
            print(f"  跳过非 8 位日期命名的 zip: {path.name}")
            continue
        stems.append(stem)
    stems.sort(reverse=True)
    return stems


def adjacent_date_pairs_newer_first(dates_desc: list[str]) -> list[tuple[str, str]]:
    """由降序日期列表生成相邻对 ``(较新, 较旧)``。"""
    return [(dates_desc[i], dates_desc[i + 1]) for i in range(len(dates_desc) - 1)]


def format_compare_zip_pair_label(newer: str, older: str) -> str:
    """生成日期对标签，例如 ``20260514vs20260511``。"""
    return f"{newer}vs{older}"


def zip_stem_to_iso_date(stem: str) -> str:
    """``YYYYMMDD`` 转为 ``YYYY-MM-DD``。"""
    if len(stem) >= 8 and stem[:8].isdigit():
        s = stem[:8]
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return stem


def extract_zip_archive_to_dir(zip_path: Path, dest_dir: Path) -> bool:
    """将 zip 解压到 dest_dir。"""
    if not zip_path.is_file():
        print(f"  zip 文件不存在: {zip_path}")
        return False
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(dest_dir)
    except (zipfile.BadZipFile, OSError) as exc:
        print(f"  解压失败: {zip_path} | {exc}")
        return False
    print(f"  已解压: {zip_path.name} -> {dest_dir}")
    return True


def remove_extract_directories(*dirs: Path) -> None:
    """删除解压临时目录。"""
    for path in dirs:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            print(f"  已删除临时目录: {path}")


def list_main_html_files(main_dir: Path) -> list[Path]:
    """列出主目录顶层 HTML 文件。"""
    if not main_dir.is_dir():
        return []
    return sorted(p for p in main_dir.glob("*.html") if p.is_file())


def build_registration_html_index(root: Path) -> dict[str, Path]:
    """建立备案号 -> HTML 路径索引（CFDI 文件名为 ``{备案号}.html``）。"""
    if not root.is_dir():
        return {}
    return {p.stem: p for p in root.glob("*.html") if p.is_file()}


def _has_diff(old_data: dict[str, Any], new_data: dict[str, str]) -> bool:
    """比较两侧解析结果是否有差异。"""
    for key in _COMPARE_FIELDS:
        old_val = (old_data.get(key) or "").strip() if isinstance(old_data.get(key), str) else ""
        new_val = (new_data.get(key) or "").strip()
        if old_val != new_val:
            return True
    return False


def _build_change_row(
    registration_number: str,
    original_path_file: str,
    compare_path_file: str,
    source_time: str,
    compare_time: str,
    old_data: dict[str, Any],
    new_data: dict[str, str],
) -> dict[str, Any]:
    """构造 ``cfdi_institution_change`` 一行记录（与 worker 6_change 一致）。"""
    row: dict[str, Any] = {
        "registration_number": registration_number,
        "original_path_file": original_path_file,
        "compare_path_file": compare_path_file,
        "source_time": source_time,
        "compare_time": compare_time,
    }
    for key in _COMPARE_FIELDS:
        old_val = (old_data.get(key) or "").strip() if isinstance(old_data.get(key), str) else ""
        new_val = (new_data.get(key) or "").strip()
        if old_val == new_val:
            row[f"{key}_old"] = None
            row[f"{key}_new"] = None
        else:
            row[f"{key}_old"] = old_val
            row[f"{key}_new"] = new_val
    return row


def compare_one_registration_pair(
    reg_no: str,
    older_path: Path,
    newer_path: Path,
    source_time: str,
    compare_time: str,
) -> dict[str, Any]:
    """解析并比对单条备案号，不写库。

    Returns:
        含 ``ok``、``row``（有差异时）、``reg_no``、``msg`` 的字典。
    """
    try:
        older_html = get_file_content(str(older_path), encoding=FILE_ENCODING)
        newer_html = get_file_content(str(newer_path), encoding=FILE_ENCODING)
        old_data = parse_from_html(older_html, reg_no)
        new_data = parse_from_html(newer_html, reg_no)
    except (ValueError, OSError) as exc:
        return {"ok": False, "row": None, "reg_no": reg_no, "msg": str(exc)}

    if not _has_diff(old_data, new_data):
        return {"ok": True, "row": None, "reg_no": reg_no, "msg": ""}

    row = _build_change_row(
        reg_no,
        str(older_path),
        str(newer_path),
        source_time,
        compare_time,
        old_data,
        new_data,
    )
    return {"ok": True, "row": row, "reg_no": reg_no, "msg": ""}


def match_main_files_batch(
    batch_paths: list[Path],
    older_by_reg: dict[str, Path],
) -> tuple[list[tuple[str, Path, Path]], int]:
    """将本批较新侧 HTML 与较旧侧索引按备案号对齐。

    Returns:
        ``(匹配成功的 (备案号, 较旧路径, 较新路径) 列表, 较旧侧缺失数)``。
    """
    matched: list[tuple[str, Path, Path]] = []
    unmatched = 0
    for newer_path in batch_paths:
        reg_no = newer_path.stem
        older_path = older_by_reg.get(reg_no)
        if older_path is None:
            unmatched += 1
            continue
        matched.append((reg_no, older_path, newer_path))
    return matched, unmatched


def process_date_pair(
    ctx: CompareContext,
    newer: str,
    older: str,
    pair_index: int,
    change_repo: CFDIInstitutionChangeRepository,
) -> dict[str, int]:
    """解压、比对并写入单个相邻日期对。"""
    pair_label = format_compare_zip_pair_label(newer, older)
    save_dir = ctx.save_dir
    zip_newer = save_dir / f"{newer}.zip"
    zip_older = save_dir / f"{older}.zip"
    newer_dir = save_dir / newer
    older_dir = save_dir / older

    remove_extract_directories(newer_dir, older_dir)
    if not extract_zip_archive_to_dir(zip_newer, newer_dir):
        return {"written": 0, "errors": 1, "unmatched": 0}
    if not extract_zip_archive_to_dir(zip_older, older_dir):
        remove_extract_directories(newer_dir)
        return {"written": 0, "errors": 1, "unmatched": 0}

    source_time = zip_stem_to_iso_date(older)
    compare_time = zip_stem_to_iso_date(newer)
    main_html_files = list_main_html_files(newer_dir)
    older_by_reg = build_registration_html_index(older_dir)

    print(f"  主目录 HTML 数量: {len(main_html_files)}")
    print(f"  对比目录已索引备案号: {len(older_by_reg)}")

    written = 0
    errors = 0
    unmatched_total = 0
    batch_size = ctx.batch_size
    thread_count = ctx.thread_count

    pbar = create_tqdm(
        total=max(0, len(main_html_files)),
        desc=f"比对-{pair_label}",
        unit="个",
        position=min(pair_index, 7),
        leave=False,
    )

    try:
        for batch_lo in range(0, len(main_html_files), batch_size):
            batch_hi = min(batch_lo + batch_size, len(main_html_files))
            batch_paths = main_html_files[batch_lo:batch_hi]
            matched, unmatched = match_main_files_batch(batch_paths, older_by_reg)
            unmatched_total += unmatched
            pbar.update(unmatched)

            with ThreadPoolExecutor(max_workers=thread_count) as executor:
                futures = [
                    executor.submit(
                        compare_one_registration_pair,
                        reg_no,
                        older_path,
                        newer_path,
                        source_time,
                        compare_time,
                    )
                    for reg_no, older_path, newer_path in matched
                ]
                for fut in as_completed(futures):
                    res = fut.result()
                    ok = bool(res.get("ok"))
                    row = res.get("row")
                    reg_no = str(res.get("reg_no", ""))
                    msg = str(res.get("msg", ""))
                    if not ok:
                        errors += 1
                        if _error_log is not None:
                            _error_log.write(f"[比对失败] {pair_label} registration_number={reg_no} | {msg}")
                        pbar.update(1)
                        continue
                    if row is None:
                        pbar.update(1)
                        continue
                    change_repo.upsert_record(row)
                    written += 1
                    pbar.update(1)
    finally:
        pbar.close()
        remove_extract_directories(newer_dir, older_dir)

    return {"written": written, "errors": errors, "unmatched": unmatched_total}


def main() -> int:
    """脚本入口：全量扫描相邻日期 zip 并写入变更表。"""
    global _error_log

    save_dir = Path(SAVE_DIR)
    if not save_dir.is_dir():
        print(f"错误: 目录不存在: {SAVE_DIR}")
        return 1

    zip_dates = list_date_zip_stems_descending(save_dir)
    if len(zip_dates) < 2:
        print(f"有效日期 zip 不足 2 个（当前 {len(zip_dates)}），无法形成相邻比对对")
        return 0

    all_pairs = adjacent_date_pairs_newer_first(zip_dates)

    _error_log = ScriptErrorLog(_SCRIPT_DIR, "compare_all_snapshots")
    log_path = _error_log.setup()
    db_config = make_db_config(
        DB_PATH,
        busy_timeout_ms=BUSY_TIMEOUT_MS,
        db_max_retries=DB_MAX_RETRIES,
        db_retry_delay=DB_RETRY_DELAY,
    )
    ctx = CompareContext(
        save_dir=save_dir,
        db_config=db_config,
        thread_count=max(1, THREAD_COUNT),
        batch_size=max(1, BATCH_SIZE),
    )

    print("CFDI 归档快照相邻日期对比")
    print(f"  保存目录: {SAVE_DIR}")
    print(f"  数据库: {DB_PATH}")
    print(f"  有效日期 zip: {len(zip_dates)}")
    print(f"  相邻日期对: {len(all_pairs)}（每次全量处理）")
    print(f"  线程: {ctx.thread_count}，每批: {ctx.batch_size}")
    print(f"  日志: {log_path}")

    init_db(db_config)
    create_tables()

    total_written = 0
    total_errors = 0
    total_unmatched = 0
    pair_failures = 0

    with get_session_local()() as session:
        change_repo = CFDIInstitutionChangeRepository(session)
        for idx, (newer, older) in enumerate(all_pairs):
            label = format_compare_zip_pair_label(newer, older)
            print(f"\n日期对 {idx + 1}/{len(all_pairs)}: {label}")
            try:
                res = process_date_pair(ctx, newer, older, idx, change_repo)
            except Exception as exc:
                pair_failures += 1
                if _error_log is not None:
                    _error_log.write(f"[日期对异常] {label}", exc=exc)
                print(f"  日期对处理异常: {exc}")
                continue

            total_written += int(res.get("written", 0))
            total_errors += int(res.get("errors", 0))
            total_unmatched += int(res.get("unmatched", 0))
            print(
                f"  本对完成: 写入={res.get('written', 0)}，"
                f"失败={res.get('errors', 0)}，较旧侧缺失={res.get('unmatched', 0)}"
            )

    print(f"\n完成: 写入={total_written}，单文件失败={total_errors}，较旧侧缺失={total_unmatched}，日期对异常={pair_failures}")
    if (total_errors > 0 or pair_failures > 0) and log_path is not None:
        print(f"  异常详情: {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

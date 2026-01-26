"""CFDI 机构变更比较单任务逻辑

从比较目录下按日期命名的子目录中读取 HTML，相邻日期两两解析比对，
有差异则写入 cfdi_institution_changes（按 registration_number、source_time、compare_time  upsert）。
"""

import json
import logging
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Set, Tuple

from tqdm import tqdm

from common.file import get_file_content
from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution_change import upsert_institution_change
from utils.page import parse_from_html

# 参与比对的字段（与 parse_from_html 的键及 cfdi_institution_changes 的 _old/_new 列对应）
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

_DATE_SUBDIR_PATTERN = re.compile(r"^\d{8}$")


def _load_compared_set(path: Path) -> Set[Tuple[str, str]]:
    """从 JSON 文件加载已比较的 (source_time, compare_time) 集合。"""
    if not path.exists():
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {tuple(p) for p in data.get("pairs", [])}
    except (OSError, json.JSONDecodeError):
        return set()


def _save_compared_pair(path: Path, compared_set: Set[Tuple[str, str]]) -> None:
    """将已比较集合写回 JSON 文件，保留原有其他字段。"""
    # 先读取原有数据（如果存在），保留其他字段
    existing_data = {}
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
        except (OSError, json.JSONDecodeError):
            # 如果读取失败，使用空字典
            existing_data = {}

    # 更新 pairs 字段，保留其他字段
    existing_data["pairs"] = [list(p) for p in sorted(compared_set)]

    # 写回文件
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            existing_data,
            f,
            ensure_ascii=False,
            indent=2,
        )


def _parse_dir_html(dir_path: Path, registration_number: str) -> Dict[str, str] | None:
    """解析子目录下 {registration_number}.html，失败返回 None。"""
    p = dir_path / f"{registration_number}.html"
    if not p.is_file():
        return None
    try:
        html = get_file_content(str(p), encoding="utf-8")
        return parse_from_html(html, registration_number)
    except (ValueError, OSError):
        return None


def _has_diff(old_data: Dict[str, str], new_data: Dict[str, str]) -> bool:
    for k in _COMPARE_FIELDS:
        ov = (old_data.get(k) or "").strip()
        nv = (new_data.get(k) or "").strip()
        if ov != nv:
            return True
    return False


def _build_row(
    registration_number: str,
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    old_data: Dict[str, str],
    new_data: Dict[str, str],
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "registration_number": registration_number,
        "original_path_file": str(source_dir / f"{registration_number}.html"),
        "compare_path_file": str(compare_dir / f"{registration_number}.html"),
        "source_time": source_time,
        "compare_time": compare_time,
    }
    # 各比较字段（含 institution_name）：相同则 _old/_new 写 NULL，不同才写入
    for k in _COMPARE_FIELDS:
        o = (old_data.get(k) or "").strip()
        n = (new_data.get(k) or "").strip()
        if o == n:
            row[f"{k}_old"] = None
            row[f"{k}_new"] = None
        else:
            row[f"{k}_old"] = o
            row[f"{k}_new"] = n
    return row


def task(
    compare_dir: Path,
    compared_path: Path | None,
    database_path: str,
    use_wal_mode: bool,
    logger: logging.Logger,
    busy_timeout_ms: int = 30000,
) -> Tuple[int, int]:
    """按日期子目录两两比较 HTML，有差异则 upsert 到 cfdi_institution_changes

    子目录名须为 8 位数字 YYYYMMDD，按名称升序后相邻成对： (d[i-1], d[i])，
    source_time=d[i-1].name，compare_time=d[i].name；只处理两边都存在的 html（stem 为 registration_number）。
    若 compared_path 非空，会跳过已记录在 compared 文件中的目录对，并在每对比较完成后追加记录。

    Args:
        compare_dir: 比较根目录（下含 20260110、20260122 等子目录）
        compared_path: 已比较记录文件路径；None 表示禁用跳过
        database_path: 数据库路径
        use_wal_mode: 是否 WAL
        logger: 日志

    Returns:
        (写入条数, 失败数)
    """
    if not compare_dir.is_dir():
        logger.error("  比较目录不存在或不是目录: %s", compare_dir)
        return 0, 0

    subdirs = [d for d in compare_dir.iterdir() if d.is_dir() and _DATE_SUBDIR_PATTERN.match(d.name)]
    subdirs.sort(key=lambda x: x.name)

    if len(subdirs) < 2:
        logger.info("  日期子目录不足 2 个，跳过比较: %s", compare_dir)
        return 0, 0

    logger.info("  日期子目录（已排序）: %s", ", ".join(d.name for d in subdirs))

    compared_set: Set[Tuple[str, str]] = _load_compared_set(compared_path) if compared_path else set()
    if compared_path and compared_set:
        logger.info("  已比较记录: %d 对", len(compared_set))

    written = 0
    errors = 0
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )

    try:
        with closing(SQLiteClient(database_path, config)) as db:
            for i in range(1, len(subdirs)):
                source_dir = subdirs[i - 1]
                compare_dir_i = subdirs[i]
                source_time = source_dir.name
                compare_time = compare_dir_i.name

                if (source_time, compare_time) in compared_set:
                    logger.info("  跳过已比较: %s vs %s", source_time, compare_time)
                    continue

                source_stems: Set[str] = {f.stem for f in source_dir.glob("*.html") if f.is_file()}
                compare_stems: Set[str] = {f.stem for f in compare_dir_i.glob("*.html") if f.is_file()}
                common = source_stems & compare_stems

                logger.info("  比较 %s vs %s，共有 %d 个备案号", source_time, compare_time, len(common))

                for reg_no in tqdm(
                    sorted(common),
                    desc=f"  {source_time} vs {compare_time}",
                    unit="个",
                    ncols=120,
                    leave=True,
                ):
                    try:
                        old_data = _parse_dir_html(source_dir, reg_no)
                        new_data = _parse_dir_html(compare_dir_i, reg_no)
                        if old_data is None or new_data is None:
                            errors += 1
                            continue
                        if not _has_diff(old_data, new_data):
                            continue
                        row = _build_row(
                            reg_no,
                            source_dir,
                            compare_dir_i,
                            source_time,
                            compare_time,
                            old_data,
                            new_data,
                        )
                        upsert_institution_change(db, row)
                        written += 1
                    except (sqlite3.Error, OSError, ValueError) as e:
                        errors += 1
                        logger.debug("  比较/写入失败: %s, %s", reg_no, e)

                if compared_path is not None:
                    compared_set.add((source_time, compare_time))
                    _save_compared_pair(compared_path, compared_set)
    except sqlite3.Error as e:
        logger.error("  数据库错误: %s", e, exc_info=True)
        raise

    return written, errors

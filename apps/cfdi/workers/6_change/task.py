"""CFDI 机构变更比较单任务逻辑

读取下载目录（download_dir）下所有 HTML，解析后按 registration_number 查库比对，
有差异则写入 cfdi_institution_changes。source_time 取库中 updated_at 的日期（仅年月日），
compare_time 取当前日期（仅年月日）。
"""

import logging
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple

from common.database import SQLiteClient
from common.file import get_file_content
from common.tqdm import create_tqdm
from database.cfdi_institution_changes import upsert_institution_change
from database.cfdi_institutions import get_institution_for_change_compare
from utils.page import parse_from_html
from utils.types import ChangeConfig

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


def _has_diff(old_data: Dict[str, Any], new_data: Dict[str, str]) -> bool:
    """比较库中记录与解析数据是否有差异。"""
    for k in _COMPARE_FIELDS:
        ov = (old_data.get(k) or "").strip() if isinstance(old_data.get(k), str) else ""
        nv = (new_data.get(k) or "").strip()
        if ov != nv:
            return True
    return False


def _date_only(dt_str: str) -> str:
    """取日期部分 YYYY-MM-DD，无时间。"""
    if not dt_str or not isinstance(dt_str, str):
        return ""
    s = dt_str.strip()
    if len(s) >= 10:
        return s[:10]
    return s


def _build_row(
    registration_number: str,
    file_path: str,
    source_time: str,
    compare_time: str,
    old_data: Dict[str, Any],
    new_data: Dict[str, str],
) -> Dict[str, Any]:
    """构造 cfdi_institution_changes 一行。source_time/compare_time 仅年月日。"""
    row: Dict[str, Any] = {
        "registration_number": registration_number,
        "original_path_file": file_path,
        "compare_path_file": file_path,
        "source_time": source_time,
        "compare_time": compare_time,
    }
    for k in _COMPARE_FIELDS:
        o = (old_data.get(k) or "").strip() if isinstance(old_data.get(k), str) else ""
        n = (new_data.get(k) or "").strip()
        if o == n:
            row[f"{k}_old"] = None
            row[f"{k}_new"] = None
        else:
            row[f"{k}_old"] = o
            row[f"{k}_new"] = n
    return row


def task(
    change_config: ChangeConfig,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """读取下载目录下所有 HTML，解析后按 registration_number 查库比对，有差异则写入 cfdi_institution_changes。

    source_time = 库中该记录的 updated_at 的日期（仅年月日），compare_time = 当前日期（仅年月日）。

    Args:
        change_config: 机构变更比较配置（download_dir、数据库等）
        logger: 日志

    Returns:
        (写入条数, 失败数)
    """
    download_dir = Path(change_config.download_dir)

    html_files = [f for f in download_dir.glob("*.html") if f.is_file()]
    if not html_files:
        logger.info("  下载目录下无 HTML 文件: %s", download_dir)
        return 0, 0

    logger.info("  待比较文件数: %d", len(html_files))

    written = 0
    errors = 0
    compare_time = datetime.now().strftime("%Y-%m-%d")
    pbar = create_tqdm(
        total=len(html_files),
        desc="  处理文件",
        unit="个",
        ncols=120,
        leave=True,
        position=0,
    )

    try:
        try:
            with closing(SQLiteClient(change_config.database_path, change_config)) as db:
                for f in html_files:
                    try:
                        registration_number = f.stem
                        try:
                            html = get_file_content(str(f), encoding="utf-8")
                            new_data = parse_from_html(html, registration_number)
                        except (ValueError, OSError) as e:
                            errors += 1
                            logger.debug("  解析失败: %s, %s", f.name, e)
                            continue

                        old_data = get_institution_for_change_compare(db, registration_number)
                        if old_data is None:
                            logger.debug("  库中无备案号: %s，跳过", registration_number)
                            continue

                        if not _has_diff(old_data, new_data):
                            continue

                        source_time = _date_only(old_data.get("updated_at") or "")
                        if not source_time:
                            source_time = compare_time

                        row = _build_row(
                            registration_number,
                            str(f),
                            source_time,
                            compare_time,
                            old_data,
                            new_data,
                        )
                        upsert_institution_change(db, row)
                        written += 1
                    finally:
                        pbar.update(1)

        except sqlite3.Error as e:
            logger.error("  数据库错误: %s", e, exc_info=True)
            raise
    finally:
        pbar.close()

    return written, errors

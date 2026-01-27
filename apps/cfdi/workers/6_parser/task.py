"""CFDI 数据解析单任务逻辑

负责读取 HTML 文件、解析数据、更新数据库的核心逻辑。
"""

import logging
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import List, Tuple

from tqdm import tqdm

from common.file import get_file_content
from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import update_cfdi_institution_data
from utils.page import parse_from_html


def _process_single_institution(
    registration_number: str,
    html_dir: Path,
    db: SQLiteClient,
    logger: logging.Logger,
) -> Tuple[bool, bool]:
    """处理单个机构数据

    读取 HTML 文件、解析内容、更新数据库。

    Args:
        registration_number: 备案号
        html_dir: HTML 文件目录
        db: 数据库连接
        logger: 日志对象

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    try:
        # 步骤1: 构建 HTML 文件路径
        html_file = html_dir / f"{registration_number}.html"
        if not html_file.exists():
            logger.warning(f"文件不存在: {html_file}")
            return False, True  # 失败，但跳过（文件不存在）

        # 步骤2: 读取 HTML 文件内容
        html_content = get_file_content(str(html_file), encoding="utf-8")

        # 步骤3: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content, registration_number)

        # 步骤4: 更新数据库（更新解析出的字段，不更新 is_manual、is_update，也不同步明细表）
        if parsed_data:
            # 创建只包含解析字段的数据字典，排除不需要更新的字段
            update_data = {}
            # 只更新解析出的基本字段，不更新 is_manual、is_update
            # 包含 registered_specialty_and_principal_investigator、supervision_inspection_info（保存到字段，但不同步明细表）
            allowed_fields = [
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
            for field in allowed_fields:
                if field in parsed_data:
                    update_data[field] = parsed_data[field]
            
            # 设置 is_parsed=1
            update_data["is_parsed"] = 1
            
            # 更新解析出的字段（包括 is_parsed）
            if update_data:
                update_cfdi_institution_data(db, registration_number, update_data)

        return True, False  # 成功

    except Exception as e:
        logger.error(
            f"处理机构数据失败: registration_number={registration_number}, error={e}",
            exc_info=True,
        )
        return False, False  # 失败


def task(
    slice: List[str],
    html_dir: Path,
    database_path: str,
    use_wal_mode: bool,
    busy_timeout_ms: int,
    logger: logging.Logger,
    thread_id: int,
) -> Tuple[int, int, List[str]]:
    """处理指定范围内的备案号（单个线程/区间的执行逻辑，由 run.py 的线程池调用）

    本线程内创建独立进度条，不入参。

    Returns:
        Tuple[int, int, List[str]]: (成功数, 失败数, 成功解析的文件名列表)
    """
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )
    success_count = 0
    error_count = 0
    successful_files = []
    thread_pbar = tqdm(
        total=len(slice),
        desc=f"线程{thread_id}",
        unit="条",
        ncols=120,
        position=thread_id - 1,
        leave=True,
    )
    try:
        with closing(SQLiteClient(database_path, config)) as db:
            for rn in slice:
                try:
                    success, skipped = _process_single_institution(
                        rn, html_dir, db, logger
                    )
                    if skipped:
                        error_count += 1
                        logger.warning("  跳过处理: registration_number=%s", rn)
                    elif success:
                        success_count += 1
                        # 记录成功解析的文件名
                        html_file = html_dir / f"{rn}.html"
                        if html_file.exists():
                            successful_files.append(html_file.name)
                        logger.info("  处理成功: registration_number=%s", rn)
                    else:
                        error_count += 1
                        logger.error("  处理失败: registration_number=%s", rn)
                except (ValueError, OSError, sqlite3.Error) as e:
                    error_count += 1
                    logger.error(
                        "  处理异常: registration_number=%s, error=%s",
                        rn,
                        e,
                        exc_info=True,
                    )
                thread_pbar.update(1)
        return (success_count, error_count, successful_files)
    finally:
        thread_pbar.close()

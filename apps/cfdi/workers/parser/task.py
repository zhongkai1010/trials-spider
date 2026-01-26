"""CFDI 数据解析单任务逻辑

负责读取 HTML 文件、解析数据、更新数据库的核心逻辑。
"""

import logging
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import List, Optional, Tuple

from tqdm import tqdm

from common.file import delete_file, get_file_content
from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_institution_address_info,
    update_cfdi_institution_data,
)
from utils.page import parse_from_html


def _process_single_institution(
    registration_number: str,
    html_dir: Path,
    save_dir: Optional[Path],
    delete_file_flag: bool,
    db: SQLiteClient,
    logger: logging.Logger,
) -> Tuple[bool, bool]:
    """处理单个机构数据

    读取 HTML 文件、解析内容、更新数据库、复制文件到公共库。

    Args:
        registration_number: 备案号
        html_dir: HTML 文件目录
        save_dir: 保存目录（可选）
        delete_file_flag: 是否删除文件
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

        # 步骤2: 查询数据库中现有的数据
        existing_data = get_institution_address_info(db, registration_number)

        # 步骤3: 读取 HTML 文件内容
        html_content = get_file_content(str(html_file), encoding="utf-8")

        # 步骤4: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content, registration_number)

        # 步骤5: 处理地址和省市区信息
        if parsed_data and "address" in parsed_data:
            parsed_address = parsed_data.get("address", "") or ""
            existing_address = (
                (existing_data.get("address", "") or "") if existing_data else ""
            )

            # 标准化地址字符串（去除首尾空白）用于比较
            parsed_address_normalized = parsed_address.strip()
            existing_address_normalized = existing_address.strip()

            # 比较解析出的地址和原有地址
            if parsed_address_normalized and (
                parsed_address_normalized != existing_address_normalized
            ):
                # 地址有变化，重置 is_manual 为 0
                parsed_data["is_manual"] = 0  # type: ignore[assignment]
                logger.debug(
                    f"地址已更新，重置 is_manual=0: registration_number={registration_number}, "
                    f"新地址={parsed_address_normalized}"
                )

        # 步骤6: 更新数据库（更新解析出的字段）
        if parsed_data:
            update_cfdi_institution_data(db, registration_number, parsed_data)

        # 步骤7: 如果提供了 save_dir，复制文件到公共库目录
        if save_dir:
            try:
                save_dir.mkdir(parents=True, exist_ok=True)
                dest_file = save_dir / html_file.name
                shutil.copy2(html_file, dest_file)
                logger.debug(f"文件已复制到公共库: {dest_file}")
            except OSError as e:
                logger.error(f"复制文件到公共库失败: {e}")

        # 步骤8: 如果配置允许，删除下载的 HTML 文件
        if delete_file_flag:
            try:
                delete_file(str(html_file))
                logger.debug(f"文件已删除: {html_file}")
            except OSError as e:
                logger.warning(f"删除文件失败: {html_file}, error={e}")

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
    save_dir: Optional[Path],
    delete_file_flag: bool,
    use_wal_mode: bool,
    busy_timeout_ms: int,
    logger: logging.Logger,
    thread_id: int,
) -> Tuple[int, int]:
    """处理指定范围内的备案号（单个线程/区间的执行逻辑，由 run.py 的线程池调用）

    本线程内创建独立进度条，不入参。
    """
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )
    success_count = 0
    error_count = 0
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
                        rn, html_dir, save_dir, delete_file_flag, db, logger
                    )
                    if skipped:
                        error_count += 1
                        logger.warning("  跳过处理: registration_number=%s", rn)
                    elif success:
                        success_count += 1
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
        return (success_count, error_count)
    finally:
        thread_pbar.close()

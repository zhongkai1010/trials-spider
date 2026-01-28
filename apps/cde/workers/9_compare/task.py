"""CDE 数据比较单任务逻辑

从比较目录下按日期命名的子目录中读取 HTML，相邻日期两两解析比对，
有差异则写入 cde_trials_change_logs（按 registration_number、collect_date upsert）。
支持多线程并发处理单个目录对的比较任务。
"""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from typing import Set, Tuple

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.change_log import upsert_cde_trials_change_log
from utils.compare import (
    COMPARE_FIELDS,
    build_change_log_row,
    has_diff,
    normalize_value,
    parse_dir_html,
)


def _compare_single_file(
    reg_no: str,
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    database_path: str,
    use_wal_mode: bool,
    busy_timeout_ms: int,
    logger: logging.Logger,
) -> Tuple[bool, bool, str]:
    """比较单个文件，返回 (是否成功, 是否写入, 错误信息)
    
    Returns:
        (是否成功, 是否写入数据库, 错误信息)
    """
    source_file_path = source_dir / f"{reg_no}.html"
    compare_file_path = compare_dir / f"{reg_no}.html"
    
    try:
        logger.info("  比较文件: %s", reg_no)
        logger.info("    源文件路径: %s", source_file_path)
        logger.info("    比较文件路径: %s", compare_file_path)
        
        old_data = parse_dir_html(source_dir, reg_no)
        new_data = parse_dir_html(compare_dir, reg_no)
        if old_data is None or new_data is None:
            logger.warning("    解析失败: %s", reg_no)
            return False, False, "解析失败"

        if not has_diff(old_data, new_data):
            logger.debug("    无差异: %s", reg_no)
            return True, False, ""  # 无差异，成功但不需要写入

        logger.info("    发现差异: %s", reg_no)

        # 记录差异详情（仅记录有差异的字段）
        diff_fields = []
        for k in COMPARE_FIELDS:
            old_val = old_data.get(k)
            new_val = new_data.get(k)
            old_norm = normalize_value(old_val)
            new_norm = normalize_value(new_val)
            if old_norm != new_norm:
                diff_fields.append(f"{k}: {repr(old_val)} -> {repr(new_val)}")
        if diff_fields:
            logger.debug("    差异字段: %s", "; ".join(diff_fields))

        row = build_change_log_row(
            reg_no,
            source_dir,
            compare_dir,
            source_time,
            compare_time,
            old_data,
            new_data,
        )

        # 每个线程使用独立的数据库连接
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=False,
            busy_timeout_ms=busy_timeout_ms,
        )
        with closing(SQLiteClient(database_path, config)) as db:
            upsert_cde_trials_change_log(db, row)

        logger.info("    已写入变更日志: %s", reg_no)
        return True, True, ""  # 成功且已写入
    except (sqlite3.Error, OSError, ValueError) as e:
        logger.error("    比较异常: %s, 错误: %s", reg_no, str(e))
        return False, False, str(e)


def task(
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    database_path: str,
    use_wal_mode: bool,
    thread_count: int,
    logger: logging.Logger,
    busy_timeout_ms: int = 30000,
) -> Tuple[int, int]:
    """按日期子目录两两比较 HTML，有差异则 upsert 到 cde_trials_change_logs

    使用多线程并发处理单个目录对的比较任务。

    Args:
        source_dir: 源目录路径
        compare_dir: 比较目录路径
        source_time: 源目录时间（YYYYMMDD）
        compare_time: 比较目录时间（YYYYMMDD）
        database_path: 数据库路径
        use_wal_mode: 是否 WAL
        thread_count: 并发线程数
        logger: 日志
        busy_timeout_ms: 数据库锁定等待超时（毫秒）

    Returns:
        (写入条数, 失败数)
    """
    # 获取两个目录中共同的注册号
    source_stems: Set[str] = {f.stem for f in source_dir.glob("*.html") if f.is_file()}
    compare_stems: Set[str] = {f.stem for f in compare_dir.glob("*.html") if f.is_file()}
    common = sorted(source_stems & compare_stems)

    if not common:
        logger.info("    无共同文件，跳过")
        return 0, 0

    written = 0
    errors = 0

    logger.info("  开始比较目录对: %s vs %s", source_time, compare_time)
    logger.info("    源目录: %s", source_dir)
    logger.info("    比较目录: %s", compare_dir)
    logger.info("    共同文件数: %d", len(common))
    
    # 使用进度条显示进度
    with tqdm(
        total=len(common),
        desc=f"    {source_time} vs {compare_time}",
        unit="个",
        ncols=120,
        leave=True,
    ) as pbar:
        # 使用线程池并发处理
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            # 提交所有任务
            future_to_reg = {
                executor.submit(
                    _compare_single_file,
                    reg_no,
                    source_dir,
                    compare_dir,
                    source_time,
                    compare_time,
                    database_path,
                    use_wal_mode,
                    busy_timeout_ms,
                    logger,
                ): reg_no
                for reg_no in common
            }

            # 收集结果
            for future in as_completed(future_to_reg):
                reg_no = future_to_reg[future]
                try:
                    success, has_written, error_msg = future.result()
                    if success:
                        if has_written:
                            written += 1
                    else:
                        errors += 1
                        logger.error("    比较失败: %s, %s", reg_no, error_msg)
                except Exception as e:
                    errors += 1
                    logger.error("    比较异常: %s, %s", reg_no, e)
                finally:
                    pbar.update(1)
                    pbar.set_postfix(注册号=reg_no[:20] if reg_no else "")

    logger.info("  比较完成: %s vs %s, 写入: %d, 失败: %d", source_time, compare_time, written, errors)
    return written, errors

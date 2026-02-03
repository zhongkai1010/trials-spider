"""CDE 数据比较单任务逻辑

从比较目录下按日期命名的子目录中读取 HTML，相邻日期两两解析比对，
有差异则写入 cde_trials_change_logs（按 registration_number、collect_date upsert）。
支持多线程并发处理单个目录对的比较任务。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from typing import List, Set, Tuple

from tqdm import tqdm

from common.database import DatabaseConfig, SQLiteClient
from database.change_log import upsert_cde_trials_change_log_batch
from utils.compare import compare_single_file_to_row
from utils.file import stem_to_reg_no
from utils.types import CompareConfig


def task(
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    compare_config: CompareConfig,
    database_config: DatabaseConfig,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """按日期子目录两两比较 HTML，有差异则 upsert 到 cde_trials_change_logs

    使用多线程并发处理单个目录对的比较任务。

    Args:
        source_dir: 源目录路径
        compare_dir: 比较目录路径
        source_time: 源目录时间（YYYYMMDD）
        compare_time: 比较目录时间（YYYYMMDD）
        compare_config: 比较任务配置
        database_config: 数据库配置
        logger: 日志

    Returns:
        (写入条数, 失败数)
    """
    source_stems: Set[str] = {f.stem for f in source_dir.glob("*.html") if f.is_file()}
    compare_stems: Set[str] = {f.stem for f in compare_dir.glob("*.html") if f.is_file()}
    source_reg_to_stem: dict[str, str] = {stem_to_reg_no(s): s for s in source_stems}
    compare_reg_to_stem: dict[str, str] = {stem_to_reg_no(s): s for s in compare_stems}
    common = sorted(source_reg_to_stem.keys() & compare_reg_to_stem.keys())

    if not common:
        logger.info("    无共同文件，跳过")
        return 0, 0

    written = 0
    errors = 0
    rows_to_write: List[dict] = []

    logger.info("  开始比较目录对: %s vs %s", source_time, compare_time)
    logger.info("    源目录: %s", source_dir)
    logger.info("    比较目录: %s", compare_dir)
    logger.info("    共同文件数: %d", len(common))

    with tqdm(
        total=len(common),
        desc=f"    {source_time} vs {compare_time}",
        unit="个",
        ncols=120,
        leave=True,
    ) as pbar:
        with ThreadPoolExecutor(max_workers=compare_config.thread_count) as executor:
            future_to_reg = {
                executor.submit(
                    compare_single_file_to_row,
                    reg_no,
                    source_reg_to_stem[reg_no],
                    compare_reg_to_stem[reg_no],
                    source_dir,
                    compare_dir,
                    source_time,
                    compare_time,
                    logger,
                ): reg_no
                for reg_no in common
            }

            for future in as_completed(future_to_reg):
                reg_no = future_to_reg[future]
                try:
                    success, row, error_msg = future.result()
                    if success:
                        if row is not None:
                            rows_to_write.append(row)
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

    # 统一使用一个连接批量写入并一次性 commit，避免每条记录建连/提交
    if rows_to_write:
        with closing(SQLiteClient(database_config.database_path, database_config)) as db:
            upsert_cde_trials_change_log_batch(db, rows_to_write)
        logger.info("    批量写入变更日志: %d 条", len(rows_to_write))

    logger.info("  比较完成: %s vs %s, 写入: %d, 失败: %d", source_time, compare_time, written, errors)
    return written, errors

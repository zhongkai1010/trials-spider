"""CFDI 研究者数据同步单任务逻辑

负责处理本区间内记录：从 registered_specialty_and_principal_investigator 解析 JSON 并同步到 cfdi_investigators。
"""

import logging
from contextlib import closing
from typing import List, Tuple

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.investigator import sync_investigators_from_json


def _process_single_investigator(
    registration_number: str,
    institution_name: str,
    json_data: str,
    db: SQLiteClient,
    logger: logging.Logger,
) -> None:
    """处理单条研究者数据：解析 JSON 并同步到明细表。

    Args:
        registration_number: 备案号
        institution_name: 机构名称
        json_data: 研究者 JSON 字符串
        db: 数据库连接
        logger: 日志对象

    Raises:
        异常不在此捕获，由 task 的循环统一处理。
    """
    sync_investigators_from_json(db, registration_number, institution_name, json_data)
    logger.debug(
        "  研究者数据同步成功: registration_number=%s",
        registration_number,
    )


def task(
    slice: List[Tuple[str, str, str]],
    database_path: str,
    use_wal_mode: bool,
    busy_timeout_ms: int,
    logger: logging.Logger,
    thread_id: int,
) -> tuple[int, int]:
    """处理指定区间内的研究者记录（单个线程的执行逻辑，由 run.py 的线程池调用）

    本线程内创建独立进度条，不入参。

    Args:
        slice: 本区间记录列表，每项为 (registration_number, institution_name, registered_specialty_and_principal_investigator)
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        busy_timeout_ms: 忙等待超时毫秒
        logger: 日志对象
        thread_id: 线程编号

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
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
            for row in slice:
                registration_number = row[0]
                institution_name = (row[1] or "").strip() if row[1] else ""
                json_data = row[2]
                try:
                    _process_single_investigator(
                        registration_number,
                        institution_name,
                        json_data,
                        db,
                        logger,
                    )
                    success_count += 1
                except Exception as e:
                    error_count += 1
                    logger.error(
                        "  研究者数据同步失败: registration_number=%s, error=%s",
                        registration_number,
                        e,
                        exc_info=True,
                    )
                thread_pbar.update(1)
        return (success_count, error_count)
    finally:
        thread_pbar.close()

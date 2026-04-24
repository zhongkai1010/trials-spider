"""中英混合研究者名称清洗 run 模块."""

from __future__ import annotations

import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.worker import worker_run
from database.trials_investigator_names import (
    count_trials_investigator_names_by_category,
    fetch_trials_investigator_names_all_by_category,
)
from utils.config import load_cn_eng_mixed_cleansing_config
from utils.name import normalize_name
from utils.types import WorkerConfig

from .task import task

_CATEGORY_CN_ENG_MIXED = "cn_eng_mixed"


def _open_sqlite_client(worker_config: WorkerConfig) -> SQLiteClient:
    """按 worker 配置创建主库连接（各步骤独立使用）。"""
    return SQLiteClient(worker_config.database_path, worker_config)


def _normalize_rows_clean_name(rows: list[dict]) -> list[dict]:
    """统一清理 rows 中的 clean_name 字段。

    clean_name 为空时回退使用 name，再做 normalize_name。
    """
    normalized: list[dict] = []
    for row in rows or []:
        item = dict(row)
        raw_clean = str(item.get("clean_name") or "").strip()
        raw_name = str(item.get("name") or "").strip()
        source = raw_clean if raw_clean else raw_name
        item["clean_name"] = normalize_name(source)
        normalized.append(item)
    return normalized


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, int | bool]:
    """中英混合研究者名称清洗主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    _ = section
    worker_config = load_cn_eng_mixed_cleansing_config(config, logger)
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  主库路径: %s", worker_config.database_path)
    logger.info("-" * 60)

    # endregion

    total = 0
    updated = 0
    skipped = 0
    error = 0
    processed = 0

    # region 步骤2: 查询 category = cn_eng_mixed 并打印总数

    logger.info(
        "步骤2: 查询 trials_investigator_names（category = %s）",
        _CATEGORY_CN_ENG_MIXED,
    )
    db_step2 = _open_sqlite_client(worker_config)
    try:
        total = count_trials_investigator_names_by_category(
            db_step2,
            category=_CATEGORY_CN_ENG_MIXED,
        )
        logger.info("  符合条件记录总数: %d", total)
    finally:
        db_step2.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 读取并统一清理 clean_name

    logger.info("步骤3: 读取数据并统一清理 clean_name")
    rows: list[dict] = []
    db_step3 = _open_sqlite_client(worker_config)
    try:
        raw_rows = fetch_trials_investigator_names_all_by_category(
            db_step3,
            category=_CATEGORY_CN_ENG_MIXED,
        )
        rows = _normalize_rows_clean_name(raw_rows)
        logger.info("  完成 clean_name 规范化: %d 条", len(rows))
    finally:
        db_step3.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 调用 task 批量处理记录

    logger.info("步骤4: 调用 task 批量处理记录")
    try:
        result = task(
            worker_config=worker_config,
            rows=rows,
            logger=logger,
        )
        processed = int(result.get("processed", 0))
        updated = int(result.get("updated", 0))
        skipped = int(result.get("skipped", 0))
        error = int(result.get("error", 0))
    except Exception as e:  # noqa: BLE001
        error = len(rows or [])
        processed = len(rows or [])
        logger.error("  调用 task 批量处理失败: %s", e, exc_info=True)
    logger.info("  本步实际遍历: %d 条", processed)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 汇总结果

    logger.info("步骤5: 汇总结果")
    logger.info("  步骤2 统计总数: %d", total)
    logger.info("  已处理条数: %d", processed)
    logger.info("  更新条数: %d", updated)
    logger.info("  跳过条数: %d", skipped)
    logger.info("  错误条数: %d", error)

    # endregion

    return {
        "ok": error == 0,
        "total": processed,
        "inserted": 0,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中英混合研究者名称清洗 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)

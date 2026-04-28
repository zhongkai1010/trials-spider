"""trials-spider 核心数据同步 run 模块。"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from common.log import LogConfig, load_log_config, remove_console_handlers, restore_handlers_from_config
from common.worker import worker_run
from utils.config import load_syn_trials_worker_config
from utils.sqlite import open_sqlite
from utils.types import SynTrialsWorkerConfig

from .task import (
    task_trials_institution_names,
    task_trials_institution_similarity,
    task_trials_investigator_names,
    task_trials_standard_institutions,
    task_trials_standard_investigators,
)

TaskFunc = Callable[[int, SynTrialsWorkerConfig, logging.Logger, str], Dict[str, int]]


def _count_pending_rows(db_path: Path, table_name: str) -> int:
    """统计指定表 ``is_sync=0`` 的总数。"""
    conn = open_sqlite(db_path, busy_timeout_ms=60000, use_wal=False)
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table_name} WHERE is_sync = 0").fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def _run_step(
    step_no: int,
    step_title: str,
    table_name: str,
    task_func: TaskFunc,
    cfg: SynTrialsWorkerConfig,
    logger: logging.Logger,
    log_config: LogConfig,
) -> Dict[str, int]:
    """执行单个步骤：先统计 ``is_sync=0`` 总数，再单线程调用 task（传入待处理行数）。"""
    logger.info("步骤%d: %s", step_no, step_title)
    total = _count_pending_rows(Path(cfg.trials_database_path), table_name)
    logger.info("  表 %s is_sync=0 总数: %d", table_name, total)
    if total <= 0:
        logger.info("  无需处理，跳过执行")
        logger.info("-" * 60)
        return {"total": 0, "processed": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  同步模式: 单线程（整批调用 task）")

    pbar_desc = f"步骤{step_no} {table_name}"
    remove_console_handlers(logger)
    try:
        stats = task_func(total, cfg, logger, pbar_desc)
    finally:
        restore_handlers_from_config(logger, log_config)
    processed = int(stats.get("processed", 0))
    inserted = int(stats.get("inserted", 0))
    skipped = int(stats.get("skipped", 0))
    error = int(stats.get("error", 0))

    logger.info("  步骤结果: 总数=%d 插入=%d 跳过=%d 失败=%d", total, inserted, skipped, error)
    logger.info("-" * 60)
    return {
        "total": total,
        "processed": processed,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """syn_trials 主流程。"""
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    cfg = load_syn_trials_worker_config(config, logger)
    logger.info("  当前任务: %s (%s)", cfg.display_name, cfg.section)
    logger.info("  trials 数据库: %s", cfg.trials_database_path)
    logger.info("  同步模式: 单线程（各步骤整批调用 task）")
    logger.info("-" * 60)

    # endregion

    log_config = load_log_config(config, section)
    log_config.clear_all = False

    steps: list[tuple[int, str, str, TaskFunc]] = [
        (2, "同步trials_standard_institutions表", "trials_standard_institutions", task_trials_standard_institutions),
        (3, "同步trials_institution_names表", "trials_institution_names", task_trials_institution_names),
        (4, "同步trials_institution_similarity表", "trials_institution_similarity", task_trials_institution_similarity),
        (5, "同步trials_standard_investigators表", "trials_standard_investigators", task_trials_standard_investigators),
        (6, "同步trials_investigator_names表", "trials_investigator_names", task_trials_investigator_names),
    ]

    total = 0
    inserted = 0
    skipped = 0
    error = 0

    for step_no, step_title, table_name, task_func in steps:
        stats = _run_step(step_no, step_title, table_name, task_func, cfg, logger, log_config)
        total += stats["total"]
        inserted += stats["inserted"]
        skipped += stats["skipped"]
        error += stats["error"]

    return {
        "ok": error == 0,
        "total": total,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口，供 ``worker_mian_run`` / ``worker_main`` 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

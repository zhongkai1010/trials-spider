"""syn_sqlite 表任务筛选与执行管线。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from apps.syn_sqlite.utils.table_sync_check import check_table_specs, count_source_rows, log_table_check
from apps.syn_sqlite.utils.table_sync_execute import execute_table_sync
from apps.syn_sqlite.utils.table_sync_models import (
    SyncTableTask,
    TableCheckResult,
    TableSyncSpec,
    empty_sync_result,
)
from common.log import Logger

SyncTaskItem = TableSyncSpec | SyncTableTask


@dataclass(frozen=True)
class SyncTaskCheckResult:
    """表任务与源/目标表检查结果的组合。"""

    task: SyncTableTask
    check: TableCheckResult


def execute_sync_task_pipeline(
    worker: Any,
    cfg: Any,
    target_db: Path,
    task_items: Sequence[SyncTaskItem],
    logger: Logger,
) -> dict[str, int]:
    """执行配置筛选后的表同步任务。

    处理流程：
    1. 将通用策略统一转换为表任务，并按 run_tables/skip_tables 筛选。
    2. 检查所选任务的源 MySQL 表与目标 SQLite 表是否存在。
    3. 每张表单独生成 Worker step，按 generic/custom 执行器同步。
    4. 汇总所有表的处理、新增、更新、跳过和失败数量。

    Args:
        worker: 当前 Worker 实例，用于复用 ``self.step``。
        cfg: Worker 配置，须包含 section、MySQL 与 SQLite 连接字段。
        target_db: 目标 SQLite 数据库路径。
        task_items: 表同步策略或表任务列表。
        logger: Worker 日志对象。

    Returns:
        含 processed/inserted/updated/skipped/error 的同步统计。
    """
    tasks = normalize_sync_tasks(task_items)  # 统一任务结构，便于配置按表筛选
    selected_tasks, selection_errors = select_sync_tasks(worker.config, cfg.section, tasks, logger)  # 读取当前 Worker 的表筛选配置
    if selection_errors > 0:  # 表名配置错误时终止当前 Worker，避免部分误同步
        return empty_sync_result(error=selection_errors)
    if not selected_tasks:  # 没有可执行表时直接返回空结果
        logger.warning("  当前 Worker 未选择任何表任务")
        return empty_sync_result()

    with worker.step(2, "检查源目标表是否存在"):
        check_pairs = check_sync_tasks(cfg, target_db, selected_tasks, logger)  # 检查所选表的源/目标存在性

    stats = _execute_checked_tasks(worker, cfg, target_db, check_pairs, logger)  # 逐表执行同步任务
    summary_step = len(selected_tasks) + 3
    with worker.step(summary_step, "汇总结果", end_division=False):
        logger.info(
            "  总待处理: {}, 插入: {}, 更新: {}, 跳过: {}, 失败: {}",
            stats["processed"],
            stats["inserted"],
            stats["updated"],
            stats["skipped"],
            stats["error"],
        )

    return stats


def parse_csv_names(raw: str | None) -> tuple[str, ...]:
    """解析配置中的逗号/分号/换行分隔名称。

    Args:
        raw: 原始配置值。

    Returns:
        去空白后的名称元组。
    """
    text = (raw or "").strip()
    if not text:  # 空配置表示不限制
        return ()
    return tuple(item.strip() for item in re.split(r"[,;，；\s]+", text) if item.strip())


def normalize_sync_tasks(task_items: Sequence[SyncTaskItem]) -> list[SyncTableTask]:
    """将表策略列表统一转换为表任务列表。

    Args:
        task_items: 表同步策略或表任务列表。

    Returns:
        表任务列表。
    """
    tasks: list[SyncTableTask] = []
    for item in task_items:  # 兼容旧的 TableSyncSpec 声明，降低 Worker 改造成本
        if isinstance(item, SyncTableTask):
            tasks.append(item)
            continue
        tasks.append(SyncTableTask.generic(item))
    return tasks


def select_sync_tasks(
    config: Any,
    section: str,
    tasks: Sequence[SyncTableTask],
    logger: Logger,
) -> tuple[list[SyncTableTask], int]:
    """按 Worker 配置筛选要执行的表任务。

    Args:
        config: 应用配置对象。
        section: 当前 Worker 配置节。
        tasks: 当前 Worker 注册的全部表任务。
        logger: Worker 日志对象。

    Returns:
        ``(选中的任务列表, 配置错误数)``。
    """
    run_names = parse_csv_names(config.get(section, "run_tables", fallback=""))  # 指定执行表时只跑白名单
    skip_names = parse_csv_names(config.get(section, "skip_tables", fallback=""))  # 未指定白名单时可排除部分表

    missing_run = [name for name in run_names if not _has_matching_task(tasks, name)]
    if missing_run:  # run_tables 拼错时终止，避免用户以为已精准同步
        logger.error("  run_tables 包含未知表任务: {}", ", ".join(missing_run))
        return [], len(missing_run)

    selected = [task for task in tasks if not run_names or _matches_any(task, run_names)]
    missing_skip = [name for name in skip_names if not _has_matching_task(tasks, name)]
    if missing_skip:  # skip_tables 拼错不阻断，只提示配置无效项
        logger.warning("  skip_tables 包含未知表任务，将忽略: {}", ", ".join(missing_skip))

    if skip_names:  # 排除列表可与 run_tables 叠加，用于临时跳过少量表
        selected = [task for task in selected if not _matches_any(task, skip_names)]

    if run_names:
        logger.info("  表筛选 run_tables: {}", ", ".join(run_names))
    elif skip_names:
        logger.info("  表筛选 skip_tables: {}", ", ".join(skip_names))
    else:
        logger.info("  表筛选: 全部表任务")
    logger.info("  本次执行表数量: {}/{}", len(selected), len(tasks))
    return selected, 0


def check_sync_tasks(
    cfg: Any,
    target_db: Path,
    tasks: Sequence[SyncTableTask],
    logger: Logger,
) -> list[SyncTaskCheckResult]:
    """检查表任务的源表与目标表状态。

    Args:
        cfg: Worker 配置。
        target_db: 目标 SQLite 数据库路径。
        tasks: 本次选择执行的表任务。
        logger: Worker 日志对象。

    Returns:
        表任务与检查结果组合列表。
    """
    check_results = check_table_specs(cfg, target_db, [task.spec for task in tasks])  # 批量检查所选表
    task_map = {(task.source_table, task.target_table): task for task in tasks}
    pairs: list[SyncTaskCheckResult] = []
    for item in check_results:  # 输出并绑定对应任务，供后续按执行器分发
        log_table_check(item, logger)
        task = task_map[(item.source_table, item.target_table)]
        pairs.append(SyncTaskCheckResult(task=task, check=item))
    return pairs


def execute_one_sync_task(
    cfg: Any,
    target_db: Path,
    task: SyncTableTask,
    logger: Logger,
) -> dict[str, int]:
    """执行单个表任务。

    Args:
        cfg: Worker 配置。
        target_db: 目标 SQLite 数据库路径。
        task: 当前表任务。
        logger: Worker 日志对象。

    Returns:
        单表同步统计。
    """
    if task.executor == "custom":  # 自定义任务交给业务专用 handler 执行
        if task.handler is None:  # 自定义任务缺少 handler 属于配置错误
            logger.error("  自定义表任务缺少执行器: {}", task.name)
            return empty_sync_result(error=1)
        return task.handler(cfg, target_db, logger)

    return execute_table_sync(
        cfg,
        target_db,
        task.spec,
        logger,
        f"{task.source_table} -> {task.target_table}",
    )


def _execute_checked_tasks(
    worker: Any,
    cfg: Any,
    target_db: Path,
    check_pairs: Sequence[SyncTaskCheckResult],
    logger: Logger,
) -> dict[str, int]:
    """逐表执行已检查通过的表任务。"""
    stats = empty_sync_result()
    for step_idx, pair in enumerate(check_pairs, start=3):  # 每张表单独作为一个同步步骤
        item = pair.check
        task = pair.task
        with worker.step(step_idx, f"同步 {item.source_table} -> {item.target_table}"):
            if not item.target_exists:  # 目标表不存在时跳过当前表
                logger.warning("  目标表不存在，跳过同步")
                continue
            if not item.source_exists:  # 源表不存在时跳过当前表
                logger.warning("  源表不存在，跳过同步")
                continue

            pending = count_source_rows(cfg, item.source_table, logger)  # 统计当前源表待处理数量
            logger.info("  表 {} 源行总数: {}", item.source_table, pending)
            stats["processed"] += pending
            if pending <= 0 and not task.spec.clear_before_sync:  # 非全量表且源表为空时跳过
                logger.info("  无需处理，跳过执行")
                continue
            if pending <= 0:  # 全量表源为空时仍清空 SQLite 目标表
                logger.info("  源表为空，仍将清空目标表")

            task_stats = execute_one_sync_task(cfg, target_db, task, logger)  # 按表任务执行器同步数据
            _merge_stats(stats, task_stats)
            logger.info(
                "  源表总数: {}, 新增: {}, 更新: {}, 跳过: {}",
                pending,
                task_stats.get("inserted", 0) or 0,
                task_stats.get("updated", 0) or 0,
                task_stats.get("skipped", 0) or 0,
            )
            if task.updated_log_label:  # 需要额外强调更新数量的表输出专用日志
                logger.info("  {}: {}", task.updated_log_label, task_stats.get("updated", 0) or 0)
    return stats


def _merge_stats(total: dict[str, int], current: dict[str, int]) -> None:
    """合并单表统计到总统计。"""
    total["inserted"] += current.get("inserted", 0) or 0
    total["updated"] += current.get("updated", 0) or 0
    total["skipped"] += current.get("skipped", 0) or 0
    total["error"] += current.get("error", 0) or 0


def _has_matching_task(tasks: Sequence[SyncTableTask], name: str) -> bool:
    """判断配置名称是否命中任一表任务。"""
    return any(_task_matches(task, name) for task in tasks)


def _matches_any(task: SyncTableTask, names: Sequence[str]) -> bool:
    """判断表任务是否命中名称集合。"""
    return any(_task_matches(task, name) for name in names)


def _task_matches(task: SyncTableTask, name: str) -> bool:
    """判断单个名称是否匹配表任务。"""
    return name in {task.name, task.source_table, task.target_table}

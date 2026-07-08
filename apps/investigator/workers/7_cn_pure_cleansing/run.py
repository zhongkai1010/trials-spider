"""纯中文研究者名称清洗 run 模块."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.investigator.utils.name_cn_pure import clean_cn_pure_name
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.investigator.trials_investigator_project import TrialsInvestigatorProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_CATEGORY_CN_PURE = "cn_pure"


@dataclass
class CnPureCleansingConfig(DatabaseConfig):
    """[cn_pure_cleansing] 纯中文研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CnPureCleansingWorker(BaseWorker):
    """纯中文研究者名称清洗 Worker。"""

    SECTION: ClassVar[str] = "cn_pure_cleansing"

    def load_config(self) -> CnPureCleansingConfig:
        """加载 cn_pure_cleansing 节点配置.

        Returns:
            解析后的 CnPureCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="纯中文研究者名称清洗")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.cn_pure_cleansing.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return CnPureCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤统计并规范化 cn_pure 的 clean_name。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        inserted = 0
        skipped = 0
        error = 0
        processed = 0
        total_rows = 0

        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计 cn_pure 记录总数
        with self.step(2, f"查询 trials_investigator_project（category = {_CATEGORY_CN_PURE}）"):
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    total_rows = TrialsInvestigatorProjectRepository(session).count_by_category(category=_CATEGORY_CN_PURE)
            except Exception as exc:
                raise DatabaseError(
                    "查询 CN_PURE 研究者记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: {}", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 多线程规范化 clean_name 并写库
        with self.step(3, "读取数据并多线程规范化 clean_name、刷新 category 并写库"):
            with session_scope(DatabaseConfig(database_path=database_path)) as session:
                rows = TrialsInvestigatorProjectRepository(session).fetch_all_by_category(category=_CATEGORY_CN_PURE)
            task_ranges = self.split_task_ranges(len(rows or []), cfg.thread_count)
            results = self._run_thread_on_rows(
                cfg,
                rows,
                task_ranges,
                CnPureCleansingWorker._task_clean_name,
                "步骤3",
            )
            agg = self.aggregate_thread_results(results)
            processed += agg["inserted"] + agg["skipped"] + agg["error"]
            inserted += agg["inserted"]
            skipped += agg["skipped"]
            error += agg["error"]
        # endregion

        # region 步骤4: 汇总各步骤统计
        with self.step(4, "汇总结果", end_division=False):
            self.logger.info("  步骤2 统计总数: {}", total_rows)
            self.logger.info("  已处理条数: {}", processed)
            self.logger.info("  更新条数: {}", inserted)
            self.logger.info("  跳过条数: {}", skipped)
            self.logger.info("  错误条数: {}", error)
        # endregion

        return self.make_result(processed, inserted, skipped, error)

    def _run_thread_on_rows(
        self,
        cfg: CnPureCleansingConfig,
        rows: list[dict[str, Any]],
        task_ranges: list[tuple[int, int]],
        task_fn: Any,
        step_label: str,
    ) -> list[dict[str, int]]:
        """对内存行列表按索引区间多线程调用指定任务函数。

        Args:
            cfg: 含 database_path、thread_count 等的配置。
            rows: 已加载到内存的 cn_pure 记录字典列表。
            task_ranges: 各线程负责的 (start, end) 闭区间列表（相对 rows 下标）。
            task_fn: 静态任务函数（如 ``_task_clean_name``）。
            step_label: 进度条与日志中的步骤标识。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的处理任务。"""
            start, end = rng
            return executor.submit(
                task_fn,
                rows,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
                step_label,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _slice_stats(
        rows: list[dict[str, Any]],
        start: int,
        end: int,
    ) -> tuple[int, int]:
        """将任务区间裁剪到 rows 有效下标范围。

        Args:
            rows: 内存中的记录列表。
            start: 区间起始下标（含）。
            end: 区间结束下标（含）。

        Returns:
            裁剪后的 (safe_start, safe_end)；若 end < start 则调用方应直接返回空统计。
        """
        safe_start = max(0, start)
        safe_end = min(end, len(rows or []) - 1)
        return safe_start, safe_end

    @staticmethod
    def _task_clean_name(
        rows: list[dict[str, Any]],
        start: int,
        end: int,
        thread_id: int,
        cfg: CnPureCleansingConfig,
        logger: Logger,
        position: int,
        worker_name: str,
        step_label: str,
        pbar_lock: threading.Lock | None,
    ) -> dict[str, int]:
        """按切片对 clean_name 规范化并写回数据库。

        Args:
            rows: 内存中的 cn_pure 记录列表。
            start: 本线程区间起始下标（含）。
            end: 本线程区间结束下标（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 单条失败时的日志记录器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。
            step_label: 当前步骤标识（如「步骤3」）。
            pbar_lock: 多线程共享的 tqdm 更新锁；为 None 时使用本地锁。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        safe_start, safe_end = CnPureCleansingWorker._slice_stats(rows, start, end)
        if safe_end < safe_start:
            return stats

        total = safe_end - safe_start + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-{step_label}线程{thread_id}[{safe_start}-{safe_end}]",
            unit="条",
            position=position,
            leave=False,
        )
        # endregion
        try:
            # region 2. 逐条规范化 clean_name 并写库
            with session_scope(cfg) as session:
                repo = TrialsInvestigatorProjectRepository(session)
                for idx in range(safe_start, safe_end + 1):
                    item = dict(rows[idx])
                    try:
                        raw_id = item.get("id")
                        if raw_id is None:
                            # 缺少 id 则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        if int(item.get("is_manual") or 0):
                            # 人工记录不参与自动清洗写回
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        row_id = int(raw_id)
                        old_clean_name = str(item.get("clean_name") or "").strip()
                        raw_name = str(item.get("name") or "").strip()
                        source = old_clean_name if old_clean_name else raw_name
                        old_category = str(item.get("category") or "")
                        new_clean_name = clean_cn_pure_name(source)
                        new_category = classify_name(new_clean_name)
                        if new_clean_name == old_clean_name and new_category == old_category:
                            stats["skipped"] += 1
                        else:
                            repo.update_clean_name_and_category(
                                row_id,
                                new_clean_name,
                                new_category,
                                commit=False,
                            )
                            stats["inserted"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception("  规范化 clean_name 失败 id={}: {}", item.get("id"), exc)
                    with _lock:
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.exception("  批量规范化 clean_name 失败: {}", exc)
            stats["error"] += max(total - (stats["inserted"] + stats["skipped"] + stats["error"]), 0)
        finally:
            # region 3. 关闭进度条
            with _lock:
                pbar.close()
            # endregion
        return stats


if __name__ == "__main__":
    CnPureCleansingWorker.main()

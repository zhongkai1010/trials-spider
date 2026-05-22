"""研究者名称分类 run 模块."""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository
from utils.name import classify_name


@dataclass
class ClassifyConfig(DatabaseConfig):
    """[classify] 研究者名称分类配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class ClassifyWorker(BaseWorker):
    """研究者名称分类 Worker。"""

    SECTION: ClassVar[str] = "classify"

    def load_config(self) -> Any:
        """加载 classify 节点配置。

        Returns:
            解析后的 ClassifyConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "classify"
        name = self.config.get(sec, "name", fallback="研究者名称分类")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.classify.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return ClassifyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行研究者名称分类全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤统计、分片并多线程重算研究者名称 category。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "查询 trials_investigator_names 总数"):
            try:
                with session_scope(database_path) as session:
                    total_rows = TrialsInvestigatorNamesRepository(session).count_all_names()
            except Exception as exc:
                raise DatabaseError(
                    "查询研究者名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需处理记录数: %d", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ClassifyConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中按任务范围并发执行名称分类。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start_idx, end_idx)`` 闭区间列表。

        Returns:
            各线程 ``_process_range`` 返回的统计字典列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的处理任务。

            Args:
                executor: ``ThreadPoolExecutor`` 实例。
                idx: 任务序号（从 1 开始）。
                rng: ``(start_idx, end_idx)`` 闭区间。

            Returns:
                ``executor.submit`` 返回的 Future。
            """
            start, end = rng
            return executor.submit(
                ClassifyWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: ClassifyConfig,
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "研究者分类",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理指定行索引闭区间 ``[start_idx, end_idx]`` 的记录并重新分类。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            logger: 子线程日志记录器。
            position: tqdm 纵向位置；默认 0。
            worker_name: 进度条前缀名称。
            pbar_lock: 多线程共享的 tqdm 锁；为 None 时新建锁。

        Returns:
            含 inserted、skipped、error 计数的统计字典。
        """
        # region 1. 初始化进度条与统计
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=limit,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion

        # region 2. 拉取记录并逐条分类写库
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsInvestigatorNamesRepository(session)
                rows = repo.fetch_for_classify_range(offset=start_idx, limit=limit)
                for row in rows or []:
                    try:
                        raw_id = row.get("id")
                        if raw_id is None:
                            # 缺少 id 则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        row_id = int(raw_id)

                        if int(row.get("is_manual") or 0) == 1:
                            # 人工标记记录不参与自动分类
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        clean_name = str(row.get("clean_name") or "").strip()
                        new_category = classify_name(clean_name)
                        old_category = str(row.get("category") or "").strip()
                        # 分类无变化则跳过，有变化则更新
                        if new_category == old_category:
                            stats["skipped"] += 1
                        elif repo.update_category_by_id(row_id=row_id, category=new_category):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except (TypeError, ValueError):
                        stats["error"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  分类处理失败 id=%s: %s",
                            row.get("id"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "  分类子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        # endregion

        return stats

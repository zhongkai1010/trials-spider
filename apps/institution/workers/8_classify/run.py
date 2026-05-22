"""数据分类 run 模块."""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db, session_scope
from databse.repositories.trials_institution_names import TrialsInstitutionNamesRepository
from utils.name import classify_name, is_cn_and_parens_only


@dataclass
class ClassifyConfig(DatabaseConfig):
    """[classify] 数据分类配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class ClassifyWorker(BaseWorker):
    """数据分类 Worker。"""

    SECTION: ClassVar[str] = "classify"

    def load_config(self) -> Any:
        """加载 classify 节点配置。

        Returns:
            解析后的 ``ClassifyConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "classify"
        name = self.config.get(sec, "name", fallback="数据分类")
        log_filename = self.config.get(sec, "log_filename", fallback="classify.log")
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
        """执行数据分类全流程。

        Returns:
            含 ok、total、inserted、skipped、error 等字段的结果字典；
            步骤被中止时返回 ``empty_result()``。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行机构名称分类主流程。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_institution_names 的记录总数"):
            try:
                init_db(db_path=database_path)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionNamesRepository(session).count_all_names()
            except Exception as exc:
                raise DatabaseError(
                    "查询机构名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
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
        worker_name: str = "数据分类",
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
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion

        # region 2. 拉取记录并逐条分类写库
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsInstitutionNamesRepository(session)
                rows = repo.fetch_all_names_range(start_idx, total)
                for row in rows:
                    try:
                        record_id: int = row["id"]
                        clean_name = str(row.get("clean_name") or "").strip()
                        name = str(row.get("name") or "").strip()
                        text_for_classify = clean_name if clean_name else name
                        # 无可用分类文本则跳过
                        if not text_for_classify:
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        old_category = str(row.get("category") or "")
                        new_category = classify_name(text_for_classify)
                        # 仅含中文与括号时强制归为 cn_pure
                        if is_cn_and_parens_only(text_for_classify):
                            new_category = "cn_pure"
                        # 分类变化则更新，否则跳过
                        if new_category != old_category:
                            repo.update_name_category(record_id, new_category)
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "CLASSIFY 处理失败: id=%s, name=%s, error=%s",
                            row.get("id"),
                            row.get("name"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "CLASSIFY 子线程处理失败: start=%d end=%d, error=%s",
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

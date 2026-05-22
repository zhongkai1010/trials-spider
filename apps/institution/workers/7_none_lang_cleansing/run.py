"""无语言名称清洗 run 模块."""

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
from utils.name_none_lang import clean_none_lang_name

_CATEGORY = "none_lang"


@dataclass
class CleansingConfig(DatabaseConfig):
    """[none_lang_cleansing] 无语言名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class NoneLangCleansingWorker(BaseWorker):
    """无语言名称清洗 Worker。"""

    SECTION: ClassVar[str] = "none_lang_cleansing"

    def load_config(self) -> Any:
        """加载 none_lang_cleansing 节点配置。

        Returns:
            解析后的 ``CleansingConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "none_lang_cleansing"
        name = self.config.get(sec, "name", fallback="无语言机构名称清理与映射")
        log_filename = self.config.get(sec, "log_filename", fallback="none_lang_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return CleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行无语言名称清洗全流程。

        Returns:
            含 ok、total、inserted、skipped、error 等字段的结果字典；
            步骤被中止时返回 ``empty_result()``。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行无语言名称清洗主流程。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_institution_names 中 category=none_lang 的记录总数"):
            try:
                init_db(db_path=database_path)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionNamesRepository(session).count_candidates(
                        category=_CATEGORY, is_manual=0
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询 NONE_LANG 名称记录总数失败",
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
        cfg: CleansingConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中按任务范围并发清洗无语言名称。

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
                NoneLangCleansingWorker._process_range,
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
        cfg: CleansingConfig,
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "无语言清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理指定行索引闭区间 ``[start_idx, end_idx]`` 的 NONE_LANG 记录。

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

        # region 2. 拉取候选记录并逐条清洗
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsInstitutionNamesRepository(session)
                rows = repo.fetch_candidates_range(
                    start_idx, total, category=_CATEGORY, is_manual=0
                )
                for row in rows:
                    try:
                        record_id_raw = row.get("id")
                        if record_id_raw is None:
                            raise ValueError("记录缺少 id 字段")
                        record_id = int(record_id_raw)
                        old_clean_name = str(row.get("clean_name") or "")
                        # 空 clean_name 直接跳过
                        if not old_clean_name.strip():
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        new_clean_name = clean_none_lang_name(old_clean_name)
                        # 有变化则写库，否则计为跳过
                        if new_clean_name != old_clean_name:
                            repo.update_name_clean_name(record_id, new_clean_name)
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  NONE_LANG clean_name 处理失败: id=%s, clean_name=%s, error=%s",
                            row.get("id"),
                            row.get("clean_name"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "NONE_LANG 子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            # 无论成功或异常均关闭进度条
            with _lock:
                pbar.close()
        # endregion

        return stats

"""CN_PURE clean_name 后处理 run 模块."""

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
from utils.name_cn_pure import clean_cn_pure_name

_CATEGORY = "cn_pure"


@dataclass
class CleansingConfig(DatabaseConfig):
    """[cn_pure_cleansing] 纯中文名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CnPureCleansingWorker(BaseWorker):
    """CN_PURE clean_name 后处理 Worker。"""

    SECTION: ClassVar[str] = "cn_pure_cleansing"

    def load_config(self) -> Any:
        """加载 cn_pure_cleansing 节点配置。

        Returns:
            解析后的 CleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_pure_cleansing"
        name = self.config.get(sec, "name", fallback="纯中文机构名称清理与映射")
        log_filename = self.config.get(sec, "log_filename", fallback="cn_pure_cleansing.log")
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
        """执行 CN_PURE 名称清洗全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤统计、分片并多线程更新 cn_pure 的 clean_name。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计 cn_pure 候选记录总数
        with self.step(2, "获取 trials_institution_names 中 category=cn_pure 的记录总数"):
            try:
                init_db(db_path=database_path)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionNamesRepository(session).count_candidates(
                        category=_CATEGORY, is_manual=0
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询 CN_PURE 名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 按线程数划分索引区间
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程按区间清洗并更新 clean_name
        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)
        # endregion

        # region 步骤5: 汇总各线程统计
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CleansingConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各索引区间的清洗任务。

        Args:
            cfg: 含 database_path、thread_count 等的配置。
            task_ranges: 各线程负责的 (start_idx, end_idx) 闭区间列表。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的清洗任务。"""
            start, end = rng
            return executor.submit(
                CnPureCleansingWorker._process_range,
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
        worker_name: str = "CN_PURE清理",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理指定行索引闭区间 ``[start_idx, end_idx]`` 的 CN_PURE 记录。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 用于记录单条处理失败的日志器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。
            pbar_lock: 多线程共享的 tqdm 更新锁；为 None 时使用本地锁。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion
        try:
            # region 2. 按区间拉取 cn_pure 候选并逐条清洗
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
                        if not old_clean_name.strip():
                            # 空 clean_name 跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        new_clean_name = clean_cn_pure_name(old_clean_name)
                        if new_clean_name != old_clean_name:
                            # clean_name 有变化则写回
                            repo.update_name_clean_name(record_id, new_clean_name)
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  CN_PURE clean_name 处理失败: id=%s, clean_name=%s, error=%s",
                            row.get("id"),
                            row.get("clean_name"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.error(
                "  CN_PURE 子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            # region 3. 关闭进度条
            with _lock:
                pbar.close()
            # endregion
        return stats

"""中文研究者名称匹配 run 模块."""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Set, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository
from databse.repositories.trials_standard_investigators import TrialsStandardInvestigatorsRepository


@dataclass
class CnMatchConfig(DatabaseConfig):
    """[cn_match] 中文研究者名称匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CnMatchWorker(BaseWorker):
    """中文研究者名称匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置。

        Returns:
            解析后的 CnMatchConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_match"
        name = self.config.get(sec, "name", fallback="中文研究者名称匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.cn_match.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return CnMatchConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行中文研究者名称匹配全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """预加载标准研究者、构建二元键索引并多线程匹配 is_manual。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "读取 trials_standard_investigators 全量标准数据"):
            try:
                with session_scope(database_path) as session:
                    standard_rows = TrialsStandardInvestigatorsRepository(
                        session
                    ).fetch_all_for_institution_name_sync()
            except Exception as exc:
                raise DatabaseError(
                    "读取标准研究者数据失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            pair_index = CnMatchWorker._build_cn_match_pair_index(standard_rows)
            self.logger.info("  标准研究者记录数: %d", len(standard_rows))
            self.logger.info("  匹配键对数: %d", len(pair_index))

        with self.step(3, "查询 trials_investigator_names 待处理总数"):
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

        with self.step(4, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges, pair_index)

        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CnMatchConfig,
        task_ranges: List[Tuple[int, int]],
        pair_index: Set[Tuple[str, str]],
    ) -> List[Dict[str, int]]:
        """在线程池中按任务范围并发执行中文匹配。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start_idx, end_idx)`` 闭区间列表。
            pair_index: 标准研究者 ``(clean_name, institution_clean_name)`` 键集合。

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
                CnMatchWorker._process_range,
                start,
                end,
                idx,
                cfg,
                pair_index,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _build_cn_match_pair_index(
        standard_rows: List[Dict[str, Any]],
    ) -> Set[Tuple[str, str]]:
        """构建标准研究者匹配键集合 ``(clean_name, institution_clean_name)``。

        Args:
            standard_rows: ``trials_standard_investigators`` 全量记录。

        Returns:
            去重后的二元键集合；任一字段为空则跳过该行。
        """
        pairs: Set[Tuple[str, str]] = set()
        for row in standard_rows or []:
            clean_name = str(row.get("clean_name") or "").strip()
            institution_clean_name = str(row.get("institution_clean_name") or "").strip()
            # 二元键均需非空
            if not clean_name or not institution_clean_name:
                continue
            pairs.add((clean_name, institution_clean_name))
        return pairs

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CnMatchConfig,
        pair_index: Set[Tuple[str, str]],
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理指定区间：按 ``(clean_name, institution_clean_name)`` 命中标准键则更新 is_manual。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            pair_index: 标准研究者二元键集合。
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

        # region 2. 拉取记录并逐条匹配标准键
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsInvestigatorNamesRepository(session)
                rows = repo.fetch_for_cn_match_range(offset=start_idx, limit=limit)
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
                            # 已人工标记则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        clean_name = str(row.get("clean_name") or "").strip()
                        institution_clean_name = str(row.get("institution_clean_name") or "").strip()
                        if not clean_name or not institution_clean_name:
                            # 匹配依赖二元键均非空
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        if (clean_name, institution_clean_name) not in pair_index:
                            # 未命中标准研究者键则跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        # 命中标准键则标记 is_manual=1
                        if repo.update_is_manual_by_id(row_id=row_id, is_manual=1):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except (TypeError, ValueError):
                        stats["error"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "  中文匹配处理失败 id=%s: %s",
                            row.get("id"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "  中文匹配子线程处理失败: start=%d end=%d, error=%s",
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

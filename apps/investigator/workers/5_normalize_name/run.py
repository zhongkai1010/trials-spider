"""研究者名称规范化 run 模块."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.name_normalize import normalize_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.investigator.trials_investigator_project import TrialsInvestigatorProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] 研究者名称规范化配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8


class NormalizeNameWorker(BaseWorker):
    """研究者名称规范化 Worker。"""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> NormalizeNameConfig:
        """加载 [normalize_name] 配置节点.

        Returns:
            解析后的 NormalizeNameConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="研究者名称规范化")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.normalize_name.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return NormalizeNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按 id 窗口分批规范化非手动记录."""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_investigator_project 中待处理记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsInvestigatorProjectRepository(session)
                    total_rows = repo.count_all_non_manual()
                    id_bounds = repo.get_non_manual_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "查询研究者记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: NormalizeNameConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """提交 id 区间到线程池."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start_id, end_id = rng
            return executor.submit(
                NormalizeNameWorker._process_range,
                start_id,
                end_id,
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
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: NormalizeNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "名称规范化",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理单个 id 区间."""
        lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = create_tqdm(
            total=max(0, end_id - start_id + 1),
            desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        last_id = start_id - 1
        try:
            while last_id < end_id:
                # keyset 小批读取，避免 OFFSET 深分页性能退化。
                with session_scope(cfg) as session:
                    repo = TrialsInvestigatorProjectRepository(session)
                    rows = repo.fetch_non_manual_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not rows:
                        break
                    for row in rows:
                        last_id = int(getattr(row, "id") or last_id)
                        try:
                            old_clean_name = str(getattr(row, "clean_name") or "")
                            old_category = str(getattr(row, "category") or "")
                            source_text = old_clean_name.strip() or str(getattr(row, "name") or "").strip()
                            new_clean_name = normalize_name(source_text)
                            new_category = classify_name(new_clean_name)
                            if new_clean_name == old_clean_name and new_category == old_category:
                                stats["skipped"] += 1
                            else:
                                setattr(row, "clean_name", new_clean_name)
                                setattr(row, "category", new_category)
                                stats["inserted"] += 1
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception(
                                "NORMALIZE 处理失败: id={}, name={}, error={}",
                                getattr(row, "id", None),
                                getattr(row, "name", ""),
                                exc,
                            )
                        with lock:
                            pbar.update(1)
                    # 批量提交保护：失败时记录该批错误并继续后续区间，避免整批丢失。
                    try:
                        session.flush()
                    except Exception as exc:
                        stats["error"] += len(rows)
                        logger.exception(
                            "NORMALIZE 批量提交失败: start_id={} end_id={} last_id={} batch_size={} error={}",
                            start_id,
                            end_id,
                            last_id,
                            len(rows),
                            exc,
                        )
                if len(rows) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("NORMALIZE 子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    NormalizeNameWorker.main()

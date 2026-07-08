"""Classify investigator names in trials_investigator_project."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.investigator.trials_investigator_project import TrialsInvestigatorProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000


@dataclass
class ClassifyConfig(DatabaseConfig):
    """[classify] config."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class ClassifyWorker(BaseWorker):
    """Refresh category for investigator name rows."""

    SECTION: ClassVar[str] = "classify"

    def load_config(self) -> ClassifyConfig:
        """Load [classify] config.

        Returns:
            解析后的 ClassifyConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="investigator classify")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.classify.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  task name: {}", name)
            self.logger.info("  thread_count: {}", max(1, thread_count))
        return ClassifyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """Run classification by id-window batches instead of OFFSET pages."""
        with self.step(1, "load config and initialize"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "count investigator name rows"):
            try:
                with session_scope(DatabaseConfig(database_path=database_path)) as session:
                    repo = TrialsInvestigatorProjectRepository(session)
                    total_rows = repo.count_all_names()
                    id_bounds = repo.get_all_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "failed to count investigator names",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  rows to process: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(3, "split id ranges"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  thread_count: {}, task_count: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "process id ranges"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "aggregate result", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ClassifyConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """Submit id ranges to thread pool."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start_id, end_id = rng
            return executor.submit(
                ClassifyWorker._process_range,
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
        cfg: ClassifyConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "classify",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """Process one id range in small transactions."""
        lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = create_tqdm(
            total=max(0, end_id - start_id + 1),
            desc=f"{worker_name}-thread{thread_id}[id:{start_id}-{end_id}]",
            unit="row",
            position=position,
            leave=False,
        )
        last_id = start_id - 1
        try:
            while last_id < end_id:
                with session_scope(cfg) as session:
                    repo = TrialsInvestigatorProjectRepository(session)
                    rows = repo.fetch_entities_id_window(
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
                            if int(getattr(row, "is_manual") or 0) == 1:
                                stats["skipped"] += 1
                                continue
                            clean_name = str(getattr(row, "clean_name") or "").strip()
                            new_category = classify_name(clean_name)
                            old_category = str(getattr(row, "category") or "").strip()
                            if new_category == old_category:
                                stats["skipped"] += 1
                            else:
                                setattr(row, "category", new_category)
                                stats["inserted"] += 1
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception("CLASSIFY failed: id={}, error={}", getattr(row, "id", None), exc)
                        finally:
                            with lock:
                                pbar.update(1)
                    session.flush()
                if len(rows) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("CLASSIFY range failed: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    ClassifyWorker.main()

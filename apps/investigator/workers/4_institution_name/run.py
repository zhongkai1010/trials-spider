"""Sync normalized institution fields into trials_investigator_name."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution_name import TrialsInstitutionNameRepository
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000


@dataclass
class InstitutionNameConfig(DatabaseConfig):
    """[institution_name] config."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    institution_database_path: str = ""


class InstitutionNameWorker(BaseWorker):
    """Sync institution clean fields for investigator names."""

    SECTION: ClassVar[str] = "institution_name"

    def load_config(self) -> Any:
        """Load [institution_name] config."""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "institution_name"
        name = self.config.get(sec, "name", fallback="investigator institution_name")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.institution_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        institution_database_path = self.config.get(sec, "database_path", fallback="")
        if self.logger:
            self.logger.info("  task name: {}", name)
            self.logger.info("  thread_count: {}", max(1, thread_count))
            self.logger.info("  main database: {}", db_cfg.database_path)
            self.logger.info("  institution database: {}", institution_database_path)
        return InstitutionNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            institution_database_path=institution_database_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """Run sync by id-window batches instead of OFFSET pages."""
        with self.step(1, "load config and initialize"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            self.require_str(cfg.institution_database_path, "institution_database_path")

        with self.step(2, "count investigator name rows"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsInvestigatorNameRepository(session)
                    names_total = repo.count_all_names()
                    id_bounds = repo.get_all_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "failed to count investigator names",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  rows to process: {}", names_total)
            if names_total <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(3, "split id ranges"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  task_count: {}", len(task_ranges))

        with self.step(4, "sync institution fields"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "aggregate result", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: InstitutionNameConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """Submit id ranges to thread pool."""

        def _submit(executor, idx, rng):
            start_id, end_id = rng
            return executor.submit(
                InstitutionNameWorker._process_range,
                start_id,
                end_id,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: InstitutionNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "institution_name",
    ) -> dict[str, int]:
        """Process one id range in small transactions."""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = create_tqdm(
            total=max(0, end_id - start_id + 1),
            desc=f"{worker_name}-thread{thread_id}[id:{start_id}-{end_id}]",
            unit="row",
            position=position,
            leave=False,
        )
        inst_cfg = DatabaseConfig(
            database_path=cfg.institution_database_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
        )
        last_id = start_id - 1
        try:
            while last_id < end_id:
                with session_scope(cfg) as session:
                    names_repo = TrialsInvestigatorNameRepository(session)
                    rows = names_repo.fetch_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not rows:
                        break
                    with session_scope(inst_cfg) as inst_session:
                        inst_repo = TrialsInstitutionNameRepository(inst_session)
                        for row in rows:
                            last_id = int(getattr(row, "id") or last_id)
                            try:
                                if int(getattr(row, "is_manual") or 0) == 1:
                                    stats["skipped"] += 1
                                    continue
                                inst = str(getattr(row, "institution_name") or "").strip()
                                if not inst:
                                    stats["skipped"] += 1
                                    continue
                                info = inst_repo.find_payload_by_name(name=inst)
                                if not info:
                                    stats["skipped"] += 1
                                    continue
                                setattr(row, "institution_clean_name", info.get("institution_clean_name"))
                                setattr(row, "country", info.get("country"))
                                setattr(row, "province", info.get("province"))
                                setattr(row, "city", info.get("city"))
                                setattr(row, "district", info.get("district"))
                                setattr(row, "address", info.get("address"))
                                stats["inserted"] += 1
                            except Exception as exc:
                                stats["error"] += 1
                                logger.exception("INSTITUTION sync failed: id={}, error={}", getattr(row, "id", None), exc)
                            finally:
                                pbar.update(1)
                    session.flush()
                if len(rows) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("institution_name range failed: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            pbar.close()
        return stats


if __name__ == "__main__":
    InstitutionNameWorker.main()

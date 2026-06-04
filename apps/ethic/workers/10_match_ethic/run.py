"""伦理委员会间匹配 run 模块.

将 trials_ethic_committee_approval 中 is_manual=0 的记录
与 trials_standard_ethic_committee 的 aliases 进行匹配，
匹配成功则更新 clean_name 并标记 is_manual=1。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.repositories.trials_standard_ethic_committee import TrialStandardEthicCommitteeRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class MatchEthicConfig(DatabaseConfig):
    """[match_ethic] 伦理委员会间匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class MatchEthicWorker(BaseWorker):
    """伦理委员会间匹配 Worker。"""

    SECTION: ClassVar[str] = "match_ethic"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "match_ethic"
        name = self.config.get(sec, "name", fallback="伦理委员会间匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="ethic.match_ethic.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return MatchEthicConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_ethic_committee_approval 中 is_manual=0 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsEthicCommitteeApprovalRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "查询伦理委员会审批记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "构建伦理委员会别名 → clean_name 映射表"):
            try:
                with get_session_local()() as session:
                    alias_map = TrialStandardEthicCommitteeRepository(session).build_alias_to_clean_name_map()
            except Exception as exc:
                raise DatabaseError(
                    "构建伦理委员会别名映射表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  别名映射数量: %d", len(alias_map))

        with self.step(4, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程匹配与更新"):
            results = self._run_thread_match(cfg, task_ranges, alias_map)

        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_match(
        self,
        cfg: MatchEthicConfig,
        task_ranges: list[tuple[int, int]],
        alias_map: dict[str, str],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                MatchEthicWorker._process_range,
                start,
                end,
                idx,
                cfg,
                alias_map,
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
        cfg: MatchEthicConfig,
        alias_map: dict[str, str],
        logger: Logger,
        position: int = 0,
        worker_name: str = "伦理委员会间匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsEthicCommitteeApprovalRepository(session)
                rows = repo.fetch_all_non_manual_range(start_idx, total)
                for row in rows:
                    try:
                        record_id = int(row.get("id") or 0)
                        name = str(row.get("name") or "").strip()
                        if not name:
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        matched = alias_map.get(name)
                        if matched:
                            existing_clean = str(row.get("clean_name") or "").strip()
                            if matched != existing_clean:
                                repo.update_clean_name_and_set_manual(record_id, matched)
                                stats["inserted"] += 1
                            else:
                                stats["skipped"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "MATCH_ETHIC 处理失败: id=%s, name=%s, error=%s",
                            row.get("id"),
                            row.get("name"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "MATCH_ETHIC 子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    MatchEthicWorker.main()

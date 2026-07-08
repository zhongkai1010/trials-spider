"""伦理委员会间匹配 run 模块.

将 trials_ethic_committee_approval 中 is_manual=0 的记录
与 trials_ethic_committee 的 aliases 进行匹配，
匹配成功则更新 clean_name；仅当命中的 trials_ethic_committee.is_manual=1 时，
才将 trials_ethic_committee_approval.is_manual 置 1。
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
from database.repositories.ethic.trials_ethic_committee import TrialEthicCommitteeRepository
from database.repositories.ethic.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


def _split_items(items: list[int], parts: int) -> list[list[int]]:
    """将 ID 列表按线程数均匀切分。"""
    if not items:
        return []
    parts = max(1, parts)
    chunk_size = max(1, (len(items) + parts - 1) // parts)
    return [items[start : start + chunk_size] for start in range(0, len(items), chunk_size)]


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

    def load_config(self) -> MatchEthicConfig:
        """加载 [match_ethic] 配置.

        Returns:
            解析后的 MatchEthicConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="伦理委员会间匹配")
        log_filename = self.config.get(self.section, "log_filename", fallback="ethic.match_ethic.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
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
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "构建伦理委员会别名 → clean_name 映射表"):
            try:
                with get_session_local()() as session:
                    alias_map = TrialEthicCommitteeRepository(session).build_alias_to_clean_name_map()
            except Exception as exc:
                raise DatabaseError(
                    "构建伦理委员会别名映射表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  别名映射数量: {}", len(alias_map))

        with self.step(4, "划分任务范围"):
            try:
                with get_session_local()() as session:
                    candidate_ids = TrialsEthicCommitteeApprovalRepository(session).fetch_all_non_manual_ids()
            except Exception as exc:
                raise DatabaseError(
                    "查询伦理委员会审批记录 ID 列表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            task_ranges = _split_items(candidate_ids, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程匹配与更新"):
            results = self._run_thread_match(cfg, task_ranges, alias_map)

        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_match(
        self,
        cfg: MatchEthicConfig,
        task_ranges: list[list[int]],
        alias_map: dict[str, dict[str, Any]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            return executor.submit(
                MatchEthicWorker._process_range,
                rng,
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
        candidate_ids: list[int],
        thread_id: int,
        cfg: MatchEthicConfig,
        alias_map: dict[str, dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "伦理委员会间匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = len(candidate_ids)
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{total}条]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            with session_scope(cfg) as session:
                repo = TrialsEthicCommitteeApprovalRepository(session)
                rows = repo.fetch_by_ids(candidate_ids)
                updates: list[dict[str, Any]] = []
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
                            matched_clean = str(matched.get("clean_name") or "").strip()
                            existing_clean = str(row.get("clean_name") or "").strip()
                            if matched_clean and matched_clean != existing_clean:
                                # 仅标准伦理委员会 is_manual=1 时才锁定 approval 记录
                                mark_manual = int(matched.get("is_manual") or 0) == 1
                                updates.append(
                                    {
                                        "id": record_id,
                                        "clean_name": matched_clean,
                                        "mark_manual": mark_manual,
                                    }
                                )
                                stats["inserted"] += 1
                            else:
                                stats["skipped"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception("MATCH_ETHIC 处理失败: id={}, name={}, error={}", row.get("id"), row.get("name"), exc)
                    with _lock:
                        pbar.update(1)
                # 批量提交保护：失败时记录该批错误并继续，避免整批丢失。
                try:
                    repo.batch_update_clean_name_and_set_manual(updates)
                except Exception as exc:
                    stats["error"] += len(updates)
                    logger.exception(
                        "MATCH_ETHIC 批量提交失败: thread={} batch_size={} error={}",
                        thread_id,
                        len(updates),
                        exc,
                    )
        except Exception as exc:
            logger.exception("MATCH_ETHIC 子线程处理失败: rows={}, error={}", total, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    MatchEthicWorker.main()

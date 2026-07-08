"""机构名称规范化 run 模块.

将 trials_institution_project 中 is_manual=0 的记录
批量写入 clean_name 与 category。

流程：
1. 统计 is_manual=0 记录数
2. 按 split_tasks 划分序号区间
3. 多线程：keyset 分页读取 → 批量 update
"""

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
from database.repositories.institution.trials_institution_project import TrialsInstitutionProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] 机构名称规范化配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 4
    update_batch_size: int = 1000


class NormalizeNameWorker(BaseWorker):
    """机构名称规范化 Worker。"""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> Any:
        """加载 normalize_name 节点配置。

        Returns:
            解析后的 NormalizeNameConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="机构名称规范化")
        log_filename = self.config.get(self.section, "log_filename", fallback="normalize_name.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=4)
        update_batch_size = self.config.getint(self.section, "update_batch_size", fallback=1000)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  更新批量大小: {}", max(1, update_batch_size))
        return NormalizeNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            update_batch_size=max(1, update_batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤统计、分片并多线程规范化机构名称。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_institution_project 中 is_manual=0 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionProjectRepository(session).count_auto_names()
            except Exception as exc:
                raise DatabaseError(
                    "查询待规范化记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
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
        """在线程池中提交各索引区间的规范化任务。"""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                NormalizeNameWorker._process_range,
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
    def _flush_update_batch(
        repo: TrialsInstitutionProjectRepository,
        pending: list[dict[str, Any]],
        stats: dict[str, int],
        cfg: NormalizeNameConfig,
    ) -> None:
        """批量提交 clean_name / category 更新。"""
        if not pending:
            return
        updated, skipped = repo.batch_update_normalize(
            pending,
            max_retries=max(1, cfg.db_max_retries),
            retry_delay=max(0.0, cfg.db_retry_delay),
        )
        stats["inserted"] += updated
        stats["skipped"] += skipped
        pending.clear()

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: NormalizeNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "名称规范化",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定序号区间：keyset 读 is_manual=0 记录 → 批量 update。"""
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1
        pending: list[dict[str, Any]] = []
        batch_size = max(1, cfg.update_batch_size)

        try:
            with session_scope(cfg) as session:
                repo = TrialsInstitutionProjectRepository(session)
                rows = repo.fetch_auto_names_keyset(start_idx, limit)
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{worker_name}-线程{thread_id}[{start_idx}-{end_idx}]",
                    unit="条",
                    position=position,
                    leave=False,
                )
                for row in rows:
                    try:
                        record_id = int(row.get("id") or 0)
                        name = str(row.get("name") or "").strip()
                        if not record_id:
                            raise ValueError("记录缺少 id 字段")
                        if not name:
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        clean_name = normalize_name(name)
                        cn = "" if clean_name is None else clean_name.strip()
                        if cn == "无":
                            cn = ""

                        pending.append(
                            {
                                "id": record_id,
                                "clean_name": cn,
                                "category": classify_name(cn),
                            }
                        )
                        if len(pending) >= batch_size:
                            NormalizeNameWorker._flush_update_batch(repo, pending, stats, cfg)
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception(
                            "  名称规范化处理失败: id={}, name={}, error={}",
                            row.get("id"),
                            row.get("name"),
                            exc,
                        )
                    with _lock:
                        pbar.update(1)

                NormalizeNameWorker._flush_update_batch(repo, pending, stats, cfg)
                with _lock:
                    pbar.close()

            logger.info(
                "  线程{}: 写入完成, inserted={} skipped={}",
                thread_id,
                stats["inserted"],
                stats["skipped"],
            )
        except Exception as exc:
            logger.exception(
                "  名称规范化子线程处理失败: start={} end={}, error={}",
                start_idx,
                end_idx,
                exc,
            )
            stats["error"] += 1
        return stats


if __name__ == "__main__":
    NormalizeNameWorker.main()

"""CDE数据机构名称清理与映射 run 模块.

将 spider-cde-trial.db 的 cde_trial_institution 表写入
trials-spider-institution.db 的 trials_institution_name 表。

流程：
1. 查源表记录总数
2. 按 split_tasks 划分序号区间
3. 多线程：keyset 分页读 cde_trial_institution → 批量 upsert
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.models import CDETrialInstitution
from database.repositories.cde_trial_institution import CDETrialInstitutionRepository
from database.repositories.trials_institution_name import TrialsInstitutionNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from common.name_classify import classify_name


@dataclass
class CdeTrialConfig(DatabaseConfig):
    """[cde_trial] CDE 机构名称清理配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 4
    upsert_batch_size: int = 1000
    cde_trial_db_path: str = ""


class CdeTrialWorker(BaseWorker):
    """CDE 数据机构名称清理与映射 Worker。"""

    SECTION: ClassVar[str] = "cde_trial"

    def load_config(self) -> Any:
        """加载 cde_trial 节点配置。

        Returns:
            解析后的 CdeTrialConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde_trial"
        name = self.config.get(sec, "name", fallback="CDE数据机构名称清理与映射")
        log_filename = self.config.get(sec, "log_filename", fallback="institution.cde.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=4)
        upsert_batch_size = self.config.getint(sec, "upsert_batch_size", fallback=1000)
        cde_trial_db_path = self.config.get("institution", "cde_trial_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  CDE数据库路径: {}", cde_trial_db_path)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  upsert 批量大小: {}", max(1, upsert_batch_size))
        return CdeTrialConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            upsert_batch_size=max(1, upsert_batch_size),
            cde_trial_db_path=cde_trial_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤统计、分片并多线程写入机构名称表。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_trial_db_path = self.require_str(cfg.cde_trial_db_path, "cde_trial_db_path")

        with self.step(2, "获取 cde_trial 中需要处理的记录总数"):
            try:
                with session_scope(DatabaseConfig(database_path=cde_trial_db_path)) as session:
                    total_rows = CDETrialInstitutionRepository(session).count_all()
            except Exception as exc:
                raise DatabaseError(
                    "查询 CDE 机构记录总数失败",
                    context={"cde_trial_db_path": cde_trial_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges, cde_trial_db_path)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CdeTrialConfig,
        task_ranges: list[tuple[int, int]],
        cde_trial_db_path: str,
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的处理任务。"""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CdeTrialWorker._process_range,
                start,
                end,
                idx,
                cfg,
                cde_trial_db_path,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _fetch_institution_rows_by_index(
        read_session: Any,
        start_idx: int,
        limit: int,
    ) -> list[CDETrialInstitution]:
        """按 id 排序后的行序号区间读取（避免大 OFFSET 全表扫描）."""
        start_id = (
            read_session.query(CDETrialInstitution.id)
            .order_by(CDETrialInstitution.id)
            .offset(start_idx)
            .limit(1)
            .scalar()
        )
        if start_id is None:
            return []
        return (
            read_session.query(CDETrialInstitution)
            .filter(CDETrialInstitution.id >= start_id)
            .order_by(CDETrialInstitution.id)
            .limit(limit)
            .all()
        )

    @staticmethod
    def _build_upsert_record(row: CDETrialInstitution) -> dict[str, Any] | None:
        """将源库行组装为 upsert 记录；机构名为空时返回 None。"""
        institution_name = (row.institution_name or "").strip()
        if not institution_name:
            return None
        registration_number = (row.registration_number or "").strip()
        return {
            "name": institution_name,
            "third_party_id": registration_number,
            "source": "cde_trial",
            "category": classify_name(institution_name),
            "country": row.country_or_region,
            "province": row.province,
            "city": row.city,
            "address": row.postal_address,
        }

    @staticmethod
    def _flush_upsert_batch(
        repo: TrialsInstitutionNameRepository,
        pending: list[dict[str, Any]],
        stats: dict[str, int],
        cfg: CdeTrialConfig,
    ) -> None:
        """将待写入批次提交到目标库并累加统计。"""
        if not pending:
            return
        written, skipped = repo.batch_upsert(
            pending,
            max_retries=max(1, cfg.db_max_retries),
            retry_delay=max(0.0, cfg.db_retry_delay),
        )
        stats["inserted"] += written
        stats["skipped"] += skipped
        pending.clear()

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CdeTrialConfig,
        cde_trial_db_path: str,
        logger: Logger,
        position: int = 0,
        worker_name: str = "CDE机构名称清理",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定行索引闭区间：keyset 读源库 → 批量 upsert。"""
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1
        pending: list[dict[str, Any]] = []
        batch_size = max(1, cfg.upsert_batch_size)

        try:
            read_cfg = DatabaseConfig(
                database_path=cde_trial_db_path,
                use_wal_mode=cfg.use_wal_mode,
                busy_timeout_ms=cfg.busy_timeout_ms,
            )
            with session_scope(read_cfg) as read_session, session_scope(cfg) as write_session:
                repo = TrialsInstitutionNameRepository(write_session)
                rows = CdeTrialWorker._fetch_institution_rows_by_index(read_session, start_idx, limit)
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{worker_name}-线程{thread_id}[{start_idx}-{end_idx}]",
                    unit="条",
                    position=position,
                    leave=False,
                )
                for row in rows:
                    record = CdeTrialWorker._build_upsert_record(row)
                    if record is None:
                        stats["skipped"] += 1
                        with _lock:
                            pbar.update(1)
                        continue

                    pending.append(record)
                    if len(pending) >= batch_size:
                        CdeTrialWorker._flush_upsert_batch(repo, pending, stats, cfg)
                    with _lock:
                        pbar.update(1)

                CdeTrialWorker._flush_upsert_batch(repo, pending, stats, cfg)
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
                "CDE 子线程处理失败: start={} end={}, error={}",
                start_idx,
                end_idx,
                exc,
            )
            stats["error"] += 1
        return stats


if __name__ == "__main__":
    CdeTrialWorker.main()

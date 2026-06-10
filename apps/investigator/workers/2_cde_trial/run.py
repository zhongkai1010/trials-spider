"""CDE 试验研究者名称同步 worker。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cde_trial_investigator import CDETrialInvestigatorRepository
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_READ_BATCH_SIZE = 1000


@dataclass
class CdeTrialConfig(DatabaseConfig):
    """[cde_trial] 任务配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    cde_trial_db_path: str = ""


class CdeTrialWorker(BaseWorker):
    """将 CDE 研究者数据同步到 trials_investigator_name。"""

    SECTION: ClassVar[str] = "cde_trial"

    def load_config(self) -> Any:
        """加载 [cde_trial] 配置。"""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde_trial"
        name = self.config.get(sec, "name", fallback="CDE 研究者同步")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.cde.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        cde_trial_db_path = self.config.get("investigator", "cde_trial_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", max(1, thread_count))
            self.logger.info("  CDE 数据库: {}", cde_trial_db_path)
        return CdeTrialConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cde_trial_db_path=cde_trial_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按源表 id 窗口批量同步 CDE 研究者数据。"""
        with self.step(1, "加载配置并初始化"):
            cfg = self.load_config_safe()
            cde_trial_db_path = self.require_str(cfg.cde_trial_db_path, "cde_trial_db_path")
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "统计可处理的 CDE 研究者记录"):
            try:
                # 先使用源库独立会话统计范围，避免目标库事务占用源库连接。
                cde_cfg = DatabaseConfig(
                    database_path=cde_trial_db_path,
                    use_wal_mode=cfg.use_wal_mode,
                    busy_timeout_ms=cfg.busy_timeout_ms,
                )
                with session_scope(cde_cfg) as session:
                    repo = CDETrialInvestigatorRepository(session)
                    total_rows = repo.count_processable()
                    id_bounds = repo.get_processable_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "统计 CDE 研究者记录失败",
                    context={"cde_trial_db_path": cde_trial_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  待处理记录数: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(3, "拆分源表 id 范围"):
            min_id, max_id = id_bounds
            # 按 id 范围拆分线程任务，避免 OFFSET 深分页在几十万数据上持续变慢。
            id_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            # 为每个 id 区间补充真实可处理记录数，避免进度条把 id 空洞也算入总量。
            task_ranges = self._build_task_ranges(cfg, id_ranges)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "批量同步 CDE 研究者记录"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CdeTrialConfig,
        task_ranges: list[tuple[int, int, int]],
    ) -> list[dict[str, int]]:
        """将源表 id 范围提交到线程池。"""

        def _submit(executor, idx, rng):
            start_id, end_id, range_total = rng
            # 每个线程处理独立 id 区间，写入端依赖批量 upsert 降低锁竞争。
            return executor.submit(
                CdeTrialWorker._process_range,
                start_id,
                end_id,
                range_total,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _build_task_ranges(
        cfg: CdeTrialConfig,
        id_ranges: list[tuple[int, int]],
    ) -> list[tuple[int, int, int]]:
        """为每个 id 区间统计真实可处理记录数。"""
        cde_cfg = DatabaseConfig(
            database_path=cfg.cde_trial_db_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
        )
        task_ranges: list[tuple[int, int, int]] = []
        with session_scope(cde_cfg) as session:
            repo = CDETrialInvestigatorRepository(session)
            for start_id, end_id in id_ranges:
                # 进度条总量使用过滤后的真实记录数，不使用可能有空洞的 id 跨度。
                range_total = repo.count_processable_id_range(start_id, end_id)
                if range_total > 0:
                    task_ranges.append((start_id, end_id, range_total))
        return task_ranges

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        range_total: int,
        thread_id: int,
        cfg: CdeTrialConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "CDE 研究者同步",
    ) -> dict[str, int]:
        """批量读取并写入一个源表 id 区间。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = create_tqdm(
            total=range_total,
            desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        # 源库和目标库使用不同会话，避免跨库读写互相持有事务。
        cde_cfg = DatabaseConfig(
            database_path=cfg.cde_trial_db_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
        )
        last_id = start_id - 1

        try:
            while last_id < end_id:
                # 按 last_id 递进读取窗口，保证分页性能稳定且不会重复处理。
                with session_scope(cde_cfg) as read_session:
                    read_repo = CDETrialInvestigatorRepository(read_session)
                    source_rows = read_repo.fetch_processable_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_READ_BATCH_SIZE,
                    )
                if not source_rows:
                    break

                last_id = int(source_rows[-1].get("id") or last_id)
                # 先转换为目标库批量 upsert 结构，缺少关键字段的记录计入跳过。
                records, skipped = CdeTrialWorker._build_target_records(source_rows)
                stats["skipped"] += skipped

                try:
                    if records:
                        # 批量写入目标库，减少逐条 upsert 带来的 SQLite 写锁开销。
                        with session_scope(cfg) as write_session:
                            names_repo = TrialsInvestigatorNameRepository(write_session)
                            result = names_repo.batch_upsert(records)
                        stats["inserted"] += result["inserted"] + result["updated"]
                        stats["skipped"] += result["skipped"]
                except Exception as exc:
                    stats["error"] += len(records)
                    logger.exception(
                        "CDE 批量写入失败: start_id={} end_id={} last_id={} batch_size={} error={}",
                        start_id,
                        end_id,
                        last_id,
                        len(records),
                        exc,
                    )

                pbar.update(len(source_rows))
                if len(source_rows) < _READ_BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("CDE 区间处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            pbar.close()
        return stats

    @staticmethod
    def _build_target_records(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        """将 CDE 源记录转换为目标库 batch_upsert 结构。"""
        records: list[dict[str, Any]] = []
        skipped = 0
        for row in rows or []:
            registration_number = str(row.get("registration_number") or "").strip()
            institution_name = str(row.get("institution_name") or "").strip()
            investigator_name = str(row.get("name") or "").strip()
            if not registration_number or not institution_name or not investigator_name:
                skipped += 1
                continue

            # 保留源库字段原值作为初始清洗值，后续清洗 worker 再统一标准化。
            records.append(
                {
                    "name": investigator_name,
                    "clean_name": investigator_name,
                    "institution_name": institution_name,
                    "institution_clean_name": institution_name,
                    "degree": str(row.get("degree") or "").strip() or None,
                    "title": str(row.get("professional_title") or "").strip() or None,
                    "phone": str(row.get("phone") or "").strip() or None,
                    "email": str(row.get("email") or "").strip() or None,
                    "category": classify_name(investigator_name),
                    "source": "cde_trial",
                    "third_party_id": registration_number,
                    "country": str(row.get("country_or_region") or "").strip() or None,
                    "province": str(row.get("province") or "").strip() or None,
                    "city": str(row.get("city") or "").strip() or None,
                    "address": str(row.get("postal_address") or "").strip() or None,
                    "is_manual": 0,
                }
            )
        return records, skipped


if __name__ == "__main__":
    CdeTrialWorker.main()

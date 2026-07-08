"""CDE伦理委员会名称收集 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cde_trial.cde_trial_ethic import CDETrialEthicRepository
from database.repositories.ethic.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CdeEthicConfig(DatabaseConfig):
    """[cde] CDE伦理委员会名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    cde_trial_db_path: str = ""


class CdeEthicWorker(BaseWorker):
    """CDE 伦理委员会名称收集 Worker。"""

    SECTION: ClassVar[str] = "cde"

    def load_config(self) -> CdeEthicConfig:
        """加载 [cde] 配置.

        Returns:
            解析后的 CdeEthicConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="CDE伦理委员会名称收集")
        log_filename = self.config.get(self.section, "log_filename", fallback="ethic.cde.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        cde_trial_db_path = self.config.get("ethic", "cde_trial_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  CDE数据库路径: {}", cde_trial_db_path)
        return CdeEthicConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cde_trial_db_path=cde_trial_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        # ── 数据流：cde_trial_ethic（CDE 试验库） → trials_ethic_committee_approval（汇总库） ──
        #  每条 CDE 记录含 name / registration_number / approval_date / review_conclusion，
        #  写入时 source 固定为 "cde_trial"。
        #  upsert 按 (name, registration_number, source) 去重，is_manual=1 的记录不覆盖。
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_trial_db_path = self.require_str(cfg.cde_trial_db_path, "cde_trial_db_path")

        with self.step(2, "获取 cde_trial_ethic 中需要处理的记录总数"):
            try:
                with session_scope(DatabaseConfig(database_path=cde_trial_db_path)) as session:
                    total_rows = CDETrialEthicRepository(session).count_all()
            except Exception as exc:
                raise DatabaseError(
                    "查询 CDE 伦理委员会记录总数失败",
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
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CdeEthicConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CdeEthicWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CdeEthicConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "CDE伦理委员会",
    ) -> dict[str, int]:
        # ── 单线程处理指定索引区间的记录 ──
        #  分两阶段：
        #   1. 读阶段：从 cde_trial_ethic 按区间拉取原始数据（外部 CDE 库）
        #   2. 写阶段：逐条 upsert 到 trials_ethic_committee_approval（本地汇总库）
        #  空名称跳过（cde_trial_ethic.name 可能为空或 NULL）。
        #  异常处理：单条失败计入 error 并继续，避免一条脏数据阻塞整区间。
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
        )
        try:
            # ── 阶段1：从 CDE 库按索引区间读取 ──
            with session_scope(DatabaseConfig(database_path=cfg.cde_trial_db_path, use_wal_mode=cfg.use_wal_mode, busy_timeout_ms=cfg.busy_timeout_ms)) as read_session:
                cde_repo = CDETrialEthicRepository(read_session)
                rows = cde_repo.fetch_range(start_idx, total)

            # ── 阶段2：写入本地汇总库（含 is_manual 保护） ──
            with session_scope(cfg) as write_session:
                repo = TrialsEthicCommitteeApprovalRepository(write_session)
                records: list[dict[str, Any]] = []
                for row in rows:
                    # cde_trial_ethic.name 可能为空/NULL，需跳过
                    name = (row.get("name") or "").strip()
                    registration_number = (row.get("registration_number") or "").strip()
                    if not name:
                        stats["skipped"] += 1
                        pbar.update(1)
                        continue
                    try:
                        # clean_name 暂取原始名称，后续由清洗 Worker 覆盖
                        records.append(
                            {
                                "name": name,
                                "clean_name": name,
                                "category": classify_name(name),
                                "third_party_id": registration_number,
                                "source": "cde_trial",
                                "approval_date": row.get("approval_date"),
                                "review_conclusion": row.get("review_conclusion"),
                            }
                        )
                    except Exception as exc:
                        # 单条失败不中断线程，记录后继续处理剩余行
                        stats["error"] += 1
                        logger.exception(
                            "CDE 伦理委员会写入失败: registration_number={}, name={}, error={}",
                            registration_number,
                            name,
                            exc,
                        )
                    pbar.update(1)
                # 批量提交保护：失败时记录该批错误并继续，避免整批丢失。
                try:
                    written, skipped = repo.batch_upsert_approvals(records)
                except Exception as exc:
                    stats["error"] += len(records)
                    logger.exception(
                        "CDE 批量写入失败: start={} end={} batch_size={} error={}",
                        start_idx,
                        end_idx,
                        len(records),
                        exc,
                    )
                    written, skipped = 0, 0
                stats["inserted"] += written
                stats["skipped"] += skipped
        except Exception as exc:
            logger.exception("CDE 伦理委员会子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            pbar.refresh()
            pbar.close()
        return stats


if __name__ == "__main__":
    CdeEthicWorker.main()

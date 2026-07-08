"""ChiCTR伦理委员会名称收集 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.chictr.ctr_trial_detail import CTRTrialDetailRepository
from database.repositories.chictr.ctr_trial_ethic import CTRTrialEthicRepository
from database.repositories.ethic.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class ChictrEthicConfig(DatabaseConfig):
    """[chictr] ChiCTR伦理委员会名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    ctr_db_path: str = ""


class ChictrEthicWorker(BaseWorker):
    """ChiCTR 伦理委员会名称收集 Worker。"""

    SECTION: ClassVar[str] = "chictr"

    def load_config(self) -> ChictrEthicConfig:
        """加载 [chictr] 配置.

        Returns:
            解析后的 ChictrEthicConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="ChiCTR伦理委员会名称收集")
        log_filename = self.config.get(self.section, "log_filename", fallback="ethic.chictr.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        ctr_db_path = self.config.get("ethic", "ctr_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  CTR数据库路径: {}", ctr_db_path)
        return ChictrEthicConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            ctr_db_path=ctr_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            ctr_db_path = self.require_str(cfg.ctr_db_path, "ctr_db_path")

        total_inserted = 0
        total_skipped = 0
        total_error = 0

        # ====== ctr_trial_ethic ======
        with self.step(2, "获取 ctr_trial_ethic 中需要处理的记录总数"):
            try:
                with session_scope(DatabaseConfig(database_path=ctr_db_path)) as session:
                    ethic_total_rows = CTRTrialEthicRepository(session).count_all()
            except Exception as exc:
                raise DatabaseError(
                    "查询 CTR 伦理委员会表记录总数失败",
                    context={"ctr_db_path": ctr_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  ctr_trial_ethic 记录总数: {}", ethic_total_rows)

        ins, skip, err = 0, 0, 0
        if ethic_total_rows > 0:
            with self.step(3, "划分 ctr_trial_ethic 任务范围"):
                task_ranges = self.split_task_ranges(ethic_total_rows, cfg.thread_count)
                self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

            with self.step(4, "多线程从 ctr_trial_ethic 处理"):
                results = self._run_ethic_thread_fetch(cfg, task_ranges)
                agg = self.aggregate_thread_results(results)
                ins, skip, err = agg["inserted"], agg["skipped"], agg["error"]
            self.logger.info("  ctr_trial_ethic 处理: 新增 {}, 跳过 {}, 失败 {}", ins, skip, err)
        total_inserted += ins
        total_skipped += skip
        total_error += err

        # ====== ctr_trial_detail ======
        with self.step(5, "获取 ctr_trial_detail 中需要处理的记录总数"):
            try:
                with session_scope(DatabaseConfig(database_path=ctr_db_path)) as session:
                    detail_total_rows = CTRTrialDetailRepository(session).count_all()
            except Exception as exc:
                raise DatabaseError(
                    "查询 CTR 试验详情表记录总数失败",
                    context={"ctr_db_path": ctr_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  ctr_trial_detail 记录总数: {}", detail_total_rows)

        ins, skip, err = 0, 0, 0
        if detail_total_rows > 0:
            with self.step(6, "划分 ctr_trial_detail 任务范围"):
                task_ranges = self.split_task_ranges(detail_total_rows, cfg.thread_count)
                self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

            with self.step(7, "多线程从 ctr_trial_detail 处理"):
                results = self._run_detail_thread_fetch(cfg, task_ranges)
                agg = self.aggregate_thread_results(results)
                ins, skip, err = agg["inserted"], agg["skipped"], agg["error"]
            self.logger.info("  ctr_trial_detail 处理: 新增 {}, 跳过 {}, 失败 {}", ins, skip, err)
        total_inserted += ins
        total_skipped += skip
        total_error += err

        with self.step(8, "汇总结果", end_division=False):
            total = total_inserted + total_skipped + total_error

        return self.make_result(total, total_inserted, total_skipped, total_error)

    def _run_ethic_thread_fetch(
        self,
        cfg: ChictrEthicConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ChictrEthicWorker._process_ethic_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    def _run_detail_thread_fetch(
        self,
        cfg: ChictrEthicConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                ChictrEthicWorker._process_detail_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_ethic_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: ChictrEthicConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """处理 ctr_trial_ethic 表中指定索引区间的记录。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"CTR伦理表-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
        )
        try:
            with session_scope(DatabaseConfig(database_path=cfg.ctr_db_path, use_wal_mode=cfg.use_wal_mode, busy_timeout_ms=cfg.busy_timeout_ms)) as read_session:
                ctr_repo = CTRTrialEthicRepository(read_session)
                rows = ctr_repo.fetch_range(start_idx, total)

            with session_scope(cfg) as write_session:
                repo = TrialsEthicCommitteeApprovalRepository(write_session)
                records: list[dict[str, Any]] = []
                for row in rows:
                    name = (row.get("ethic_committee_name") or "").strip()
                    if not name:
                        stats["skipped"] += 1
                        pbar.update(1)
                        continue
                    registration_number = (row.get("registration_number") or "").strip()
                    try:
                        records.append(
                            {
                                "name": name,
                                "clean_name": name,
                                "category": classify_name(name),
                                "third_party_id": registration_number,
                                "source": "ctr_trial",
                                "approval_date": row.get("ethic_committee_approval_date"),
                                "review_conclusion": row.get("ethic_committee_approved"),
                                "approval_number": row.get("ethic_committee_no"),
                                "contact_name": row.get("ethic_committee_contact_name"),
                                "contact_phone": row.get("ethic_committee_contact_phone"),
                                "contact_email": row.get("ethic_committee_contact_email"),
                                "contact_address": row.get("ethic_committee_contact_address"),
                            }
                        )
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception(
                            "CTR 伦理表写入失败: registration_number={}, name={}, error={}",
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
                        "CTR 伦理表批量写入失败: start={} end={} batch_size={} error={}",
                        start_idx,
                        end_idx,
                        len(records),
                        exc,
                    )
                    written, skipped = 0, 0
                stats["inserted"] += written
                stats["skipped"] += skipped
            # endregion
        # endregion
        # region 3. 提交并统计
        except Exception as exc:
            logger.exception("ChiCTR 伦理委员会子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            # region 4. 关闭进度条
            pbar.refresh()
            pbar.close()
            # endregion
        return stats

    @staticmethod
    def _process_detail_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: ChictrEthicConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """处理 ctr_trial_detail 表中指定索引区间的伦理委员会记录。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"CTR详情表-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
        )
        try:
            with session_scope(DatabaseConfig(database_path=cfg.ctr_db_path, use_wal_mode=cfg.use_wal_mode, busy_timeout_ms=cfg.busy_timeout_ms)) as read_session:
                detail_repo = CTRTrialDetailRepository(read_session)
                rows = detail_repo.fetch_range(start_idx, total)

            with session_scope(cfg) as write_session:
                repo = TrialsEthicCommitteeApprovalRepository(write_session)
                records: list[dict[str, Any]] = []
                for row in rows:
                    name = (row.get("ethic_committee_name") or "").strip()
                    if not name:
                        stats["skipped"] += 1
                        pbar.update(1)
                        continue
                    registration_number = (row.get("registration_number") or "").strip()
                    try:
                        records.append(
                            {
                                "name": name,
                                "clean_name": name,
                                "category": classify_name(name),
                                "third_party_id": registration_number,
                                "source": "ctr_trial",
                                "approval_date": row.get("ethic_committee_approval_date"),
                                "review_conclusion": row.get("ethic_committee_approved"),
                                "approval_number": row.get("ethic_committee_no"),
                                "contact_name": row.get("ethic_committee_contact_name"),
                                "contact_phone": row.get("ethic_committee_contact_phone"),
                                "contact_email": row.get("ethic_committee_contact_email"),
                                "contact_address": row.get("ethic_committee_contact_address"),
                            }
                        )
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception(
                            "CTR 详情表写入失败: registration_number={}, name={}, error={}",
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
                        "CTR 详情表批量写入失败: start={} end={} batch_size={} error={}",
                        start_idx,
                        end_idx,
                        len(records),
                        exc,
                    )
                    written, skipped = 0, 0
                stats["inserted"] += written
                stats["skipped"] += skipped
        except Exception as exc:
            logger.exception("CTR 详情表子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            pbar.refresh()
            pbar.close()
        return stats


if __name__ == "__main__":
    ChictrEthicWorker.main()

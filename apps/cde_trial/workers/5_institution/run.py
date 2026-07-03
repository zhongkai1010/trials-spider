"""机构数据提取 run 模块。

步骤1: 加载配置和初始化
步骤2: 统计所有记录
步骤3: 任务分配
步骤4: 多线程提取机构数据
步骤5: 结果汇总和统计
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.cde_trial.constants import APP_NAME
from apps.cde_trial.utils.db_write import CDE_TRIAL_DB_WRITE_LOCK, retry_commit_session
from apps.cde_trial.utils.extract import extract_institutions
from common.base_worker import BaseWorker
from common.log import Logger
from common.str_utils import val
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.repositories.cde_trial_institution import CDETrialInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class InstitutionConfig(DatabaseConfig):
    """[institution] 机构提取配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    batch_size: int = 100


class InstitutionWorker(BaseWorker):
    """机构提取 Worker：多线程从 cde_trial 提取机构信息到 cde_trial_institution。"""

    SECTION: ClassVar[str] = "institution"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="机构提取")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_institution.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=1)
        batch_size = self.config.getint(self.section, "batch_size", fallback=100)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", thread_count)
            self.logger.info("  批量提交条数: {}", batch_size)
        return InstitutionConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: InstitutionConfig = self.load_config_safe()

        with self.step(2, "统计所有记录"):
            init_db(cfg)
            with get_session_local()() as session:
                total_count = CDETrialRepository(session).count_parsed()
            if total_count <= 0:
                self.logger.warning("  无记录，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  记录总数: {}", total_count)

        with self.step(3, "任务分配"):
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}，任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程提取机构数据"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(self, cfg: InstitutionConfig, task_ranges: list[tuple[int, int]]) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的提取结果。

        Args:
            cfg: worker 配置。
            task_ranges: ``[(start, end), ...]`` 每个任务范围（闭区间）。

        Returns:
            各线程返回的 ``{"inserted":n, "skipped":n, "error":n}`` 列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                InstitutionWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        process_id: int,
        institution_config: InstitutionConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        total = end_index - start_index + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{APP_NAME}-机构[{start_index}-{end_index}]",
            unit="条",
            position=position,
        )
        success_count = 0
        error_count = 0
        batch_size = max(1, institution_config.batch_size)
        trials_since_commit = 0
        init_db(institution_config)
        with get_session_local()() as session:
            trials_repo = CDETrialRepository(session)
            inst_repo = CDETrialInstitutionRepository(session)
            institution_columns = [
                "registration_number",
                "principal_investigator_info",
                "participating_institutions_info",
                "first_public_info_date",
                "trial_classification",
                "trial_phase",
                "design_type",
                "trial_scope",
                "trial_status",
            ]
            rows = trials_repo.fetch_parsed_range(start_index, total, columns=institution_columns)
            for r in rows:
                reg = val(r.get("registration_number"))
                if not reg:
                    error_count += 1
                    pbar.update(1)
                    continue
                try:
                    institutions = list(extract_institutions(r))
                    with CDE_TRIAL_DB_WRITE_LOCK:
                        for inst in institutions:
                            inst_repo.upsert_record(**inst, commit=False)
                        success_count += 1
                        trials_since_commit += 1
                        if trials_since_commit >= batch_size:
                            retry_commit_session(session, institution_config, desc="cde_trial_institution batch")
                            trials_since_commit = 0
                except Exception as e:
                    # 当前试验提取失败时回滚本批事务，避免脏数据进入后续提交
                    session.rollback()
                    trials_since_commit = 0
                    error_count += 1
                    logger.exception("线程 {}: registration_number={} 处理失败: {}", process_id, reg, e)
                pbar.set_postfix(注册号=reg[:20] if reg else "")
                pbar.update(1)

            if trials_since_commit > 0:
                with CDE_TRIAL_DB_WRITE_LOCK:
                    retry_commit_session(session, institution_config, desc="cde_trial_institution final")
            logger.info(
                "线程 {}: 范围 [{}-{}] 完成，成功={}，失败={}",
                process_id,
                start_index,
                end_index,
                success_count,
                error_count,
            )
        pbar.close()

        return {
            "inserted": success_count,
            "skipped": 0,
            "error": error_count,
        }


if __name__ == "__main__":
    InstitutionWorker.main()

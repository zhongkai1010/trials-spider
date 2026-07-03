"""试验药物提取 run 模块。

步骤1: 加载配置和初始化
步骤2: 统计所有记录
步骤3: 任务分配
步骤4: 多线程提取试验药物数据
步骤5: 结果汇总和统计
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.cde_trial.constants import APP_NAME
from apps.cde_trial.utils.db_write import CDE_TRIAL_DB_WRITE_LOCK, retry_commit_session
from apps.cde_trial.utils.test_drug_parse import load_test_drug_items, parse_test_drug_name, parse_test_drug_usage
from common.base_worker import BaseWorker
from common.log import Logger
from common.str_utils import val
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.repositories.cde_trial_drug import CDETrialDrugRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class DrugConfig(DatabaseConfig):
    """[drug] 试验药物提取配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    batch_size: int = 100


class DrugWorker(BaseWorker):
    """试验药物提取 Worker：多线程从 cde_trial 提取试验药物信息到 cde_trial_drug。"""

    SECTION: ClassVar[str] = "drug"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="试验药物提取")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_drug.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=1)
        batch_size = self.config.getint(self.section, "batch_size", fallback=100)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", thread_count)
            self.logger.info("  批量提交条数: {}", batch_size)
        return DrugConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: DrugConfig = self.load_config_safe()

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

        with self.step(4, "多线程提取试验药物数据"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _run_thread_fetch(self, cfg: DrugConfig, task_ranges: list[tuple[int, int]]) -> list[dict[str, int]]:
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
                DrugWorker._process_range,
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
        cfg: DrugConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        total = end_index - start_index + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{APP_NAME}-试验药[{start_index}-{end_index}]",
            unit="条",
            position=position,
        )
        rows_upserted = 0
        success_trials = 0
        error_trials = 0
        batch_size = max(1, cfg.batch_size)
        trials_since_commit = 0
        init_db(cfg)
        with get_session_local()() as session:
            trials_repo = CDETrialRepository(session)
            drug_repo = CDETrialDrugRepository(session)
            _drug_columns = [
                "registration_number",
                "drug_name",
                "drug_type",
                "indication",
                "test_drug",
            ]
            rows = trials_repo.fetch_parsed_range(start_index, total, columns=_drug_columns)
            for r in rows:
                reg = val(r.get("registration_number"))
                if not reg:
                    error_trials += 1
                    pbar.update(1)
                    continue
                try:
                    drug_name = val(r.get("drug_name"))
                    drug_type = val(r.get("drug_type"))
                    indication = val(r.get("indication"))
                    items = load_test_drug_items(r.get("test_drug"))
                    with CDE_TRIAL_DB_WRITE_LOCK:
                        for item in items:
                            name_parts = parse_test_drug_name(item.get("name"))
                            usage_parts = parse_test_drug_usage(item.get("usage"))
                            drug_repo.upsert_record(
                                registration_number=reg,
                                drug_name=drug_name,
                                drug_type=drug_type,
                                indication=indication,
                                generic_name_cn=name_parts["generic_name_cn"],
                                generic_name_en=name_parts["generic_name_en"],
                                product_name=name_parts["product_name"],
                                dosage_form=usage_parts["dosage_form"],
                                specification=usage_parts["specification"],
                                dosage_usage=usage_parts["dosage_usage"],
                                treatment_duration=usage_parts["treatment_duration"],
                                commit=False,
                            )
                            rows_upserted += 1
                        success_trials += 1
                        trials_since_commit += 1
                        if trials_since_commit >= batch_size:
                            retry_commit_session(session, cfg, desc="cde_trial_drug batch")
                            trials_since_commit = 0
                except Exception as e:
                    error_trials += 1
                    session.rollback()
                    trials_since_commit = 0
                    logger.exception("线程 {}: registration_number={} 处理失败: {}", process_id, reg, e)
                pbar.set_postfix(注册号=reg[:20] if reg else "")
                pbar.update(1)

            if trials_since_commit > 0:
                with CDE_TRIAL_DB_WRITE_LOCK:
                    retry_commit_session(session, cfg, desc="cde_trial_drug final")
            logger.info(
                "线程 {}: 范围 [{}-{}] 完成，成功试验={}，失败试验={}，写入药物明细行={}",
                process_id,
                start_index,
                end_index,
                success_trials,
                error_trials,
                rows_upserted,
            )
        pbar.close()

        return {
            "inserted": rows_upserted,
            "skipped": 0,
            "error": error_trials,
        }


if __name__ == "__main__":
    DrugWorker.main()

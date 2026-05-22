"""试验统计指标计算 run 模块。

步骤1: 加载配置和初始化
步骤2: 统计所有记录
步骤3: 任务分配
步骤4: 多线程计算试验统计指标
步骤5: 结果汇总和统计
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from apps.cde_trial.constants import APP_NAME
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.str_utils import val
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db, retry_on_database_lock
from databse.repositories.cde_trials import CDETrialsRepository
from databse.repositories.cde_trials_drug import CDETrialsDrugRepository
from databse.repositories.cde_trials_ethics import CDETrialsEthicsRepository
from databse.repositories.cde_trials_institutions import CDETrialsInstitutionsRepository
from databse.repositories.cde_trials_investigators import CDETrialsInvestigatorsRepository
from databse.repositories.cde_trials_statistics import CDETrialsStatisticsRepository

# 多线程写入 cde_trials_statistics 时串行化 commit，避免 SQLite database is locked
_STATISTICS_DB_WRITE_LOCK = threading.Lock()  # 多线程写 cde_trials_statistics 串行化 commit


@dataclass
class StatisticsConfig(BrowserConfig, DatabaseConfig):
    """[statistics] 试验统计指标计算配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    batch_size: int = 100


class StatisticsWorker(BaseWorker):
    """统计指标计算 Worker：多线程计算试验统计指标并写入 cde_trials_statistics。"""

    SECTION: ClassVar[str] = "statistics"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "statistics"
        name = self.config.get(sec, "name", fallback="统计指标计算")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_statistics.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=1)
        batch_size = self.config.getint(sec, "batch_size", fallback=100)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  并发线程数: %d", thread_count)
            self.logger.info("  批量提交条数: %d", batch_size)
        return StatisticsConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: StatisticsConfig = self.load_config_safe()

        with self.step(2, "统计所有记录"):
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                total_count = CDETrialsRepository(session).count_parsed()
            if total_count <= 0:
                self.logger.info("  无记录，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  记录总数: %d", total_count)

        with self.step(3, "任务分配"):
            task_ranges: List[Tuple[int, int]] = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d，任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程计算统计指标"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  处理总数: %d", total)
            self.logger.info("  成功试验: %d", agg["inserted"])
            self.logger.info("  跳过数: %d", agg["skipped"])
            self.logger.info("  失败试验: %d", agg["error"])
            if total > 0:
                self.logger.info("  成功率: %.2f%%", agg["inserted"] / total * 100)

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _run_thread_fetch(self, cfg: StatisticsConfig, task_ranges: List[Tuple[int, int]]) -> List[Dict[str, int]]:
        """在线程池中提交并收集各线程的计算结果。

        Args:
            cfg: worker 配置。
            task_ranges: ``[(start, end), ...]`` 每个任务范围（闭区间）。

        Returns:
            各线程返回的 ``{"inserted":n, "skipped":n, "error":n}`` 列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                StatisticsWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    # ============================================================
    # 统计计算辅助方法
    # ============================================================

    @staticmethod
    def _parse_date(val_str: Optional[str]) -> Optional[date]:
        if not val_str:
            return None
        s = val_str.strip()
        if not s:
            return None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def _days_between(start: Optional[date], end: Optional[date]) -> Optional[int]:
        if start is None or end is None:
            return None
        return max(0, (end - start).days)

    @staticmethod
    def _safe_ratio(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
        if numerator is None or denominator is None or denominator == 0:
            return None
        return round(numerator / denominator * 100, 2)

    @staticmethod
    def _count_lines(text: Optional[str]) -> int:
        if not text:
            return 0
        lines = [line.strip() for line in text.split("\n")]
        return sum(1 for line in lines if line)

    @staticmethod
    def _count_items(text: Optional[str]) -> int:
        if not text:
            return 0
        s = text.strip()
        if s.startswith("["):
            try:
                arr = json.loads(s)
                return len(arr) if isinstance(arr, list) else 1
            except (json.JSONDecodeError, TypeError):
                pass
        parts = re.split(r"[；;]", s)
        return sum(1 for p in parts if p.strip())

    @staticmethod
    def _has_content(val_str: Optional[str]) -> int:
        if not val_str:
            return 0
        s = val_str.strip()
        if not s or s in ("暂未填写", "暂无", "无", "-", "/"):
            return 0
        return 1

    @staticmethod
    def _is_yes(value: Optional[str]) -> int:
        if not value:
            return 0
        s = value.strip()
        return 1 if s in ("是", "有", "是（Yes）", "Yes", "yes") else 0

    @staticmethod
    def _compute_statistics(
        row: dict,
        *,
        drug_repo: CDETrialsDrugRepository,
        inst_repo: CDETrialsInstitutionsRepository,
        inv_repo: CDETrialsInvestigatorsRepository,
        eth_repo: CDETrialsEthicsRepository,
    ) -> dict:
        reg = val(row.get("registration_number")) or ""
        result: dict[str, Any] = {"registration_number": reg}

        trial_phase = val(row.get("trial_phase"))
        design_type = val(row.get("design_type"))
        randomization = val(row.get("randomization"))
        blinding = val(row.get("blinding"))
        trial_scope = val(row.get("trial_scope"))
        drug_type = val(row.get("drug_type"))
        trial_status = val(row.get("trial_status"))
        gender = val(row.get("gender"))
        age = val(row.get("age"))
        healthy = val(row.get("healthy_volunteers"))
        combined = val(row.get("combined_medication"))
        dmc = val(row.get("data_monitoring_committee"))
        insurance = val(row.get("insurance_for_subjects"))
        results_summary = val(row.get("clinical_trial_results_summary"))
        inclusion = val(row.get("inclusion_criteria"))
        exclusion = val(row.get("exclusion_criteria"))
        primary_e = val(row.get("primary_endpoints"))
        secondary_e = val(row.get("secondary_endpoints"))

        result["trial_phase"] = trial_phase
        result["design_type"] = design_type
        result["randomization"] = randomization
        result["blinding"] = blinding
        result["trial_scope"] = trial_scope
        result["drug_type"] = drug_type
        result["trial_status"] = trial_status
        result["gender_requirement"] = gender
        result["age_requirement"] = age
        result["has_dmc"] = StatisticsWorker._is_yes(dmc)
        result["has_insurance"] = StatisticsWorker._is_yes(insurance)
        result["has_results_summary"] = StatisticsWorker._has_content(results_summary)
        result["is_terminated_early"] = 1 if trial_status and ("终止" in trial_status or "暂停" in trial_status) else 0
        result["allows_healthy_volunteers"] = 1 if healthy and ("是" in healthy) else 0
        result["is_combined_medication"] = 1 if combined and ("是" in combined) else 0

        inc_count = StatisticsWorker._count_lines(inclusion)
        exc_count = StatisticsWorker._count_lines(exclusion)
        result["inclusion_criteria_count"] = inc_count
        result["exclusion_criteria_count"] = exc_count
        result["criteria_total_count"] = inc_count + exc_count

        result["primary_endpoint_count"] = StatisticsWorker._count_items(primary_e)
        result["secondary_endpoint_count"] = StatisticsWorker._count_items(secondary_e)

        result["test_drug_count"] = drug_repo.count_by_registration_number(reg)
        result["control_drug_count"] = 0

        target_domestic = row.get("target_enrollment_domestic")
        target_foreign = row.get("target_enrollment_foreign")
        actual_domestic = row.get("total_actual_enrollment_domestic")
        actual_foreign = row.get("total_actual_enrollment_foreign")

        target_dom = int(target_domestic) if target_domestic is not None else None
        target_for = int(target_foreign) if target_foreign is not None else None
        actual_dom = int(actual_domestic) if actual_domestic is not None else None
        actual_for = int(actual_foreign) if actual_foreign is not None else None

        target_overall = (target_dom or 0) + (target_for or 0)
        actual_overall = (actual_dom or 0) + (actual_for or 0)

        result["enrollment_completion_rate_domestic"] = StatisticsWorker._safe_ratio(actual_dom, target_dom)
        result["enrollment_completion_rate_foreign"] = StatisticsWorker._safe_ratio(actual_for, target_for)
        result["enrollment_completion_rate_overall"] = StatisticsWorker._safe_ratio(actual_overall, target_overall)
        result["domestic_contribution_rate"] = StatisticsWorker._safe_ratio(actual_dom, actual_overall)

        total_centers, domestic_centers, foreign_centers = inst_repo.count_centers_by_registration_number(reg)
        result["participating_center_count"] = total_centers
        result["domestic_center_count"] = domestic_centers
        result["foreign_center_count"] = foreign_centers

        result["avg_enrollment_per_center_domestic"] = (
            round(actual_dom / domestic_centers, 2) if actual_dom and domestic_centers else None
        )
        result["avg_enrollment_per_center_foreign"] = None

        result["pi_count"] = inv_repo.count_principal_by_registration_number(reg)

        consent_dom = StatisticsWorker._parse_date(val(row.get("first_consent_date_domestic")))
        completion_dom = StatisticsWorker._parse_date(val(row.get("completion_date_domestic")))
        enrollment_dom = StatisticsWorker._parse_date(val(row.get("first_enrollment_date_domestic")))

        result["trial_total_duration_days"] = StatisticsWorker._days_between(consent_dom, completion_dom)

        earliest_approval = StatisticsWorker._parse_date(val(eth_repo.min_approval_date_by_registration_number(reg)))
        result["startup_time_days"] = StatisticsWorker._days_between(earliest_approval, consent_dom)

        result["recruitment_period_days"] = StatisticsWorker._days_between(enrollment_dom, completion_dom)
        result["followup_period_days"] = None

        if actual_dom and result["recruitment_period_days"] and result["recruitment_period_days"] > 0:
            result["enrollment_speed_domestic"] = round(actual_dom / result["recruitment_period_days"], 2)
        else:
            result["enrollment_speed_domestic"] = None

        if actual_for and result["recruitment_period_days"] and result["recruitment_period_days"] > 0:
            result["enrollment_speed_foreign"] = round(actual_for / result["recruitment_period_days"], 2)
        else:
            result["enrollment_speed_foreign"] = None

        duration = result["trial_total_duration_days"]
        rate_overall = result["enrollment_completion_rate_overall"]
        if rate_overall and duration:
            result["enrollment_efficiency_index"] = round(rate_overall / (duration / 30.0), 2)
        else:
            result["enrollment_efficiency_index"] = None

        rate_dom = result["enrollment_completion_rate_domestic"]
        contrib = result["domestic_contribution_rate"]
        if rate_dom and contrib:
            result["domestic_contribution_index"] = round(rate_dom * contrib / 100, 2)
        else:
            result["domestic_contribution_index"] = None

        result["complexity_index"] = round(
            inc_count + exc_count + result["secondary_endpoint_count"] + total_centers, 2
        )

        result["calc_version"] = "1.0"

        return result

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        process_id: int,
        cfg: StatisticsConfig,
        logger: logging.Logger,
        position: int = 0,
    ) -> Dict[str, int]:
        total = end_index - start_index + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{APP_NAME}-统计计算[{start_index}-{end_index}]",
            unit="条",
            position=position,
        )
        success_trials = 0
        error_trials = 0
        batch_size = max(1, cfg.batch_size)
        trials_since_commit = 0
        init_db(db_path=cfg.database_path)
        with get_session_local()() as session:
            trials_repo = CDETrialsRepository(session)
            drug_repo = CDETrialsDrugRepository(session)
            inst_repo = CDETrialsInstitutionsRepository(session)
            inv_repo = CDETrialsInvestigatorsRepository(session)
            eth_repo = CDETrialsEthicsRepository(session)
            stats_repo = CDETrialsStatisticsRepository(session)
            _stats_columns = [
                "registration_number",
                "test_drug",
                "control_drug",
                "drug_type",
                "target_enrollment_domestic",
                "target_enrollment_foreign",
                "target_enrollment",
                "current_enrollment_domestic",
                "current_enrollment_foreign",
                "current_enrollment",
                "total_actual_enrollment_domestic",
                "total_actual_enrollment_foreign",
                "total_actual_enrollment",
                "first_consent_date_domestic",
                "first_consent_date_foreign",
                "first_enrollment_date_domestic",
                "first_enrollment_date_foreign",
                "completion_date_domestic",
                "completion_date_foreign",
                "participating_institutions_info",
                "principal_investigator_info",
                "trial_phase",
                "design_type",
                "randomization",
                "blinding",
                "trial_scope",
                "data_monitoring_committee",
                "insurance_for_subjects",
                "primary_endpoints",
                "secondary_endpoints",
                "inclusion_criteria",
                "exclusion_criteria",
                "gender",
                "age",
                "healthy_volunteers",
                "combined_medication",
                "trial_status",
                "clinical_trial_results_summary",
            ]
            rows = trials_repo.fetch_parsed_range(start_index, total, columns=_stats_columns)
            for r in rows:
                reg = val(r.get("registration_number"))
                if not reg:
                    error_trials += 1
                    pbar.update(1)
                    continue
                try:
                    stats = StatisticsWorker._compute_statistics(
                        r,
                        drug_repo=drug_repo,
                        inst_repo=inst_repo,
                        inv_repo=inv_repo,
                        eth_repo=eth_repo,
                    )
                    stats_repo.upsert_row(stats, commit=False)
                    success_trials += 1
                    trials_since_commit += 1
                    if trials_since_commit >= batch_size:
                        StatisticsWorker._commit_statistics_session(
                            session,
                            max_retries=cfg.db_max_retries,
                            retry_delay=cfg.db_retry_delay,
                        )
                        trials_since_commit = 0
                except Exception as e:
                    error_trials += 1
                    session.rollback()
                    trials_since_commit = 0
                    logger.error(
                        "线程 %d: registration_number=%s 处理失败: %s",
                        process_id,
                        reg,
                        e,
                        exc_info=True,
                    )
                pbar.set_postfix(注册号=reg[:20] if reg else "")
                pbar.update(1)

            if trials_since_commit > 0:
                StatisticsWorker._commit_statistics_session(
                    session,
                    max_retries=cfg.db_max_retries,
                    retry_delay=cfg.db_retry_delay,
                )
            logger.info(
                "线程 %d: 范围 [%d-%d] 完成，成功试验=%d，失败试验=%d",
                process_id,
                start_index,
                end_index,
                success_trials,
                error_trials,
            )

        pbar.close()

        return {
            "inserted": success_trials,
            "skipped": 0,
            "error": error_trials,
        }

    @staticmethod
    def _commit_statistics_session(
        session,
        *,
        max_retries: int = 5,
        retry_delay: float = 0.3,
    ) -> None:
        """提交统计批次事务，带写锁与 database is locked 重试。"""

        def _op() -> None:
            with _STATISTICS_DB_WRITE_LOCK:
                session.commit()

        retry_on_database_lock(
            _op,
            desc="commit cde_trials_statistics batch",
            max_retries=max_retries,
            retry_delay=retry_delay,
        )

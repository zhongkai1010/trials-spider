"""试验统计指标计算 run 模块。

步骤1: 加载配置和初始化
步骤2: 统计所有记录
步骤3: 任务分配
步骤4: 多线程计算试验统计指标
步骤5: 结果汇总和统计
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any, ClassVar

from apps.cde_trial.constants import APP_NAME
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.log import Logger
from common.str_utils import val
from common.tqdm import create_tqdm
from database import get_session_local, init_db, retry_on_database_lock
from database.repositories.cde_trial import CDETrialRepository
from database.repositories.cde_trial_drug import CDETrialDrugRepository
from database.repositories.cde_trial_ethic import CDETrialEthicRepository
from database.repositories.cde_trial_institution import CDETrialInstitutionRepository
from database.repositories.cde_trial_investigator import CDETrialInvestigatorRepository
from database.repositories.cde_trial_statistic import CDETrialStatisticRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

# 多线程写入 cde_trial_statistic 时串行化 commit，避免 SQLite database is locked
_STATISTICS_DB_WRITE_LOCK = threading.Lock()  # 多线程写 cde_trial_statistic 串行化 commit


@dataclass
class StatisticsConfig(BrowserConfig, DatabaseConfig):
    """[statistics] 试验统计指标计算配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    batch_size: int = 100


class StatisticsWorker(BaseWorker):
    """统计指标计算 Worker：多线程计算试验统计指标并写入 cde_trial_statistic。"""

    SECTION: ClassVar[str] = "statistics"

    def load_config(self) -> Any:
        # 加载数据库和浏览器配置（来自通用配置段）
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        # 读取 [statistics] 段专有配置项
        name = self.config.get(self.section, "name", fallback="统计指标计算")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_statistics.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=1)
        batch_size = self.config.getint(self.section, "batch_size", fallback=100)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", thread_count)
            self.logger.info("  批量提交条数: {}", batch_size)
        # 合并所有配置为 StatisticsConfig 实例，确保 thread_count 和 batch_size 至少为 1
        return StatisticsConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        # 步骤1：加载配置，解析 StatisticsConfig
        with self.step(1, "加载配置和初始化"):
            cfg: StatisticsConfig = self.load_config_safe()

        # 步骤2：连接数据库，统计已解析的试验记录总数
        with self.step(2, "统计所有记录"):
            init_db(cfg)
            with get_session_local()() as session:
                total_count = CDETrialRepository(session).count_parsed()
            if total_count <= 0:
                self.logger.info("  无记录，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  记录总数: {}", total_count)

        # 步骤3：将 total_count 条记录按线程数均匀切分为多个任务区间
        with self.step(3, "任务分配"):
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}，任务数: {}", cfg.thread_count, len(task_ranges))

        # 步骤4：并发执行各任务区间的统计计算
        with self.step(4, "多线程计算统计指标"):
            results = self._run_thread_fetch(cfg, task_ranges)

        # 步骤5：汇总所有线程的计算结果（成功/跳过/失败数），计算成功率
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  处理总数: {}", total)
            self.logger.info("  成功试验: {}", agg["inserted"])
            self.logger.info("  跳过数: {}", agg["skipped"])
            self.logger.info("  失败试验: {}", agg["error"])
            if total > 0:
                self.logger.info("  成功率: {:.2f}%", agg["inserted"] / total * 100)

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _run_thread_fetch(self, cfg: StatisticsConfig, task_ranges: list[tuple[int, int]]) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的计算结果。

        Args:
            cfg: worker 配置。
            task_ranges: ``[(start, end), ...]`` 每个任务范围（闭区间）。

        Returns:
            各线程返回的 ``{"inserted":n, "skipped":n, "error":n}`` 列表。
        """

        # 闭包辅助：在线程池中提交单个范围的计算任务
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

        # 使用基类线程池方法并行执行所有任务区间，等待全部完成后返回结果列表
        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    # ============================================================
    # 统计计算辅助方法
    # ============================================================

    @staticmethod
    def _parse_date(val_str: str | None) -> date | None:
        """将字符串解析为 date 对象，支持多种常见日期格式；解析失败返回 None。"""
        if not val_str:
            return None
        s = val_str.strip()
        if not s:
            return None
        # 依次尝试 4 种常见日期格式
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        return None

    @staticmethod
    def _days_between(start: date | None, end: date | None) -> int | None:
        """计算两个日期之间的天数差，任一为 None 时返回 None，结果不小于 0。"""
        if start is None or end is None:
            return None
        return max(0, (end - start).days)

    @staticmethod
    def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
        """安全计算百分比，除数为 0 或任一为 None 时返回 None。"""
        if numerator is None or denominator is None or denominator == 0:
            return None
        return round(numerator / denominator * 100, 2)

    @staticmethod
    def _count_lines(text: str | None) -> int:
        """按换行符拆分文本，统计非空行数。"""
        if not text:
            return 0
        lines = [line.strip() for line in text.split("\n")]
        return sum(1 for line in lines if line)

    @staticmethod
    def _count_items(text: str | None) -> int:
        """统计条数：优先尝试 JSON 数组解析，否则按中文分号/英文分号分隔统计。"""
        if not text:
            return 0
        s = text.strip()
        # 如果以 [ 开头，尝试解析为 JSON 数组
        if s.startswith("["):
            try:
                arr = json.loads(s)
                return len(arr) if isinstance(arr, list) else 1
            except (json.JSONDecodeError, TypeError):
                pass
        # 退化为按分号分隔计数
        parts = re.split(r"[；;]", s)
        return sum(1 for p in parts if p.strip())

    @staticmethod
    def _has_content(val_str: str | None) -> int:
        """判断字段是否有实际内容，空值或占位文本返回 0，有内容返回 1。"""
        if not val_str:
            return 0
        s = val_str.strip()
        if not s or s in ("暂未填写", "暂无", "无", "-", "/"):
            return 0
        return 1

    @staticmethod
    def _is_yes(value: str | None) -> int:
        """判断字段值是否为肯定的语义值（是/有），是返回 1，否则返回 0。"""
        if not value:
            return 0
        s = value.strip()
        return 1 if s in ("是", "有", "是（Yes）", "Yes", "yes") else 0

    @staticmethod
    def _compute_statistics(
        row: dict,
        *,
        drug_count_map: dict[str, int],
        center_count_map: dict[str, tuple[int, int, int]],
        pi_count_map: dict[str, int],
        approval_date_map: dict[str, str | None],
    ) -> dict:
        """根据单条试验原始记录计算全部统计指标。

        Args:
            row: 数据库查询返回的一行试验记录（dict 形式）。
            drug_count_map: 登记号到试验药物数量的映射。
            center_count_map: 登记号到试验中心数量的映射。
            pi_count_map: 登记号到主要研究者数量的映射。
            approval_date_map: 登记号到最早伦理批准日期的映射。

        Returns:
            包含所有统计指标字段的字典，key 为统计表列名。
        """
        reg = val(row.get("registration_number")) or ""
        result: dict[str, Any] = {"registration_number": reg}

        # ========================
        # 1. 试验设计基本信息
        # ========================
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

        # 直接映射的文本字段
        result["trial_phase"] = trial_phase
        result["design_type"] = design_type
        result["randomization"] = randomization
        result["blinding"] = blinding
        result["trial_scope"] = trial_scope
        result["drug_type"] = drug_type
        result["trial_status"] = trial_status
        result["gender_requirement"] = gender
        result["age_requirement"] = age
        # 布尔语义字段（有/是 → 1）
        result["has_dmc"] = StatisticsWorker._is_yes(dmc)
        result["has_insurance"] = StatisticsWorker._is_yes(insurance)
        result["has_results_summary"] = StatisticsWorker._has_content(results_summary)
        result["is_terminated_early"] = 1 if trial_status and ("终止" in trial_status or "暂停" in trial_status) else 0
        result["allows_healthy_volunteers"] = 1 if healthy and ("是" in healthy) else 0
        result["is_combined_medication"] = 1 if combined and ("是" in combined) else 0

        # ========================
        # 2. 筛选条件统计（纳入/排除标准）
        # ========================
        inclusion = val(row.get("inclusion_criteria"))
        exclusion = val(row.get("exclusion_criteria"))
        inc_count = StatisticsWorker._count_lines(inclusion)
        exc_count = StatisticsWorker._count_lines(exclusion)
        result["inclusion_criteria_count"] = inc_count
        result["exclusion_criteria_count"] = exc_count
        result["criteria_total_count"] = inc_count + exc_count

        # ========================
        # 3. 终点指标统计
        # ========================
        primary_e = val(row.get("primary_endpoints"))
        secondary_e = val(row.get("secondary_endpoints"))
        result["primary_endpoint_count"] = StatisticsWorker._count_items(primary_e)
        result["secondary_endpoint_count"] = StatisticsWorker._count_items(secondary_e)

        # ========================
        # 4. 试验药物统计
        # ========================
        result["test_drug_count"] = drug_count_map.get(reg, 0)
        result["control_drug_count"] = 0

        # ========================
        # 5. 入组人数与完成率
        # ========================
        target_domestic = row.get("target_enrollment_domestic")
        target_foreign = row.get("target_enrollment_foreign")
        actual_domestic = row.get("total_actual_enrollment_domestic")
        actual_foreign = row.get("total_actual_enrollment_foreign")

        # None 安全转 int
        target_dom = int(target_domestic) if target_domestic is not None else None
        target_for = int(target_foreign) if target_foreign is not None else None
        actual_dom = int(actual_domestic) if actual_domestic is not None else None
        actual_for = int(actual_foreign) if actual_foreign is not None else None

        # 总体目标入组数与总体实际入组数
        target_overall = (target_dom or 0) + (target_for or 0)
        actual_overall = (actual_dom or 0) + (actual_for or 0)

        # 入组完成率 = 实际入组 / 目标入组 × 100%
        result["enrollment_completion_rate_domestic"] = StatisticsWorker._safe_ratio(actual_dom, target_dom)
        result["enrollment_completion_rate_foreign"] = StatisticsWorker._safe_ratio(actual_for, target_for)
        result["enrollment_completion_rate_overall"] = StatisticsWorker._safe_ratio(actual_overall, target_overall)
        # 国内贡献率 = 国内实际入组 / 总体实际入组 × 100%
        result["domestic_contribution_rate"] = StatisticsWorker._safe_ratio(actual_dom, actual_overall)

        # ========================
        # 6. 试验中心统计
        # ========================
        total_centers, domestic_centers, foreign_centers = center_count_map.get(reg, (0, 0, 0))
        result["participating_center_count"] = total_centers
        result["domestic_center_count"] = domestic_centers
        result["foreign_center_count"] = foreign_centers

        # 国内单中心平均入组人数
        result["avg_enrollment_per_center_domestic"] = round(actual_dom / domestic_centers, 2) if actual_dom and domestic_centers else None
        result["avg_enrollment_per_center_foreign"] = None

        # ========================
        # 7. 主要研究者统计
        # ========================
        result["pi_count"] = pi_count_map.get(reg, 0)

        # ========================
        # 8. 时间节点与周期统计
        # ========================
        consent_dom = StatisticsWorker._parse_date(val(row.get("first_consent_date_domestic")))
        completion_dom = StatisticsWorker._parse_date(val(row.get("completion_date_domestic")))
        enrollment_dom = StatisticsWorker._parse_date(val(row.get("first_enrollment_date_domestic")))

        # 试验总时长 = 首例知情同意 → 试验完成
        result["trial_total_duration_days"] = StatisticsWorker._days_between(consent_dom, completion_dom)

        # 启动时间 = 最早伦理批准 → 首例知情同意
        earliest_approval = StatisticsWorker._parse_date(val(approval_date_map.get(reg)))
        result["startup_time_days"] = StatisticsWorker._days_between(earliest_approval, consent_dom)

        # 招募周期 = 首例入组 → 试验完成
        result["recruitment_period_days"] = StatisticsWorker._days_between(enrollment_dom, completion_dom)
        result["followup_period_days"] = None

        # ========================
        # 9. 入组速度（入组人数 / 招募天数）
        # ========================
        if actual_dom and result["recruitment_period_days"] and result["recruitment_period_days"] > 0:
            result["enrollment_speed_domestic"] = round(actual_dom / result["recruitment_period_days"], 2)
        else:
            result["enrollment_speed_domestic"] = None

        if actual_for and result["recruitment_period_days"] and result["recruitment_period_days"] > 0:
            result["enrollment_speed_foreign"] = round(actual_for / result["recruitment_period_days"], 2)
        else:
            result["enrollment_speed_foreign"] = None

        # ========================
        # 10. 综合指标
        # ========================
        # 入组效率指数 = 总体完成率 / (总时长/30)，表示每 30 天完成的入组比例
        duration = result["trial_total_duration_days"]
        rate_overall = result["enrollment_completion_rate_overall"]
        if rate_overall and duration:
            result["enrollment_efficiency_index"] = round(rate_overall / (duration / 30.0), 2)
        else:
            result["enrollment_efficiency_index"] = None

        # 国内贡献指数 = 国内完成率 × 国内贡献率 / 100
        rate_dom = result["enrollment_completion_rate_domestic"]
        contrib = result["domestic_contribution_rate"]
        if rate_dom and contrib:
            result["domestic_contribution_index"] = round(rate_dom * contrib / 100, 2)
        else:
            result["domestic_contribution_index"] = None

        # 试验复杂度指数 = 纳入标准数 + 排除标准数 + 次要终点数 + 参与中心数
        result["complexity_index"] = round(inc_count + exc_count + result["secondary_endpoint_count"] + total_centers, 2)

        result["calc_version"] = "1.0"

        return result

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        process_id: int,
        cfg: StatisticsConfig,
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """单个线程处理指定范围的试验记录，逐条计算统计指标并写入数据库。

        Args:
            start_index: 起始记录索引（含）。
            end_index: 结束记录索引（含）。
            process_id: 线程编号，用于日志标识。
            cfg: 统计指标计算配置。
            logger: 日志记录器。
            position: tqdm 进度条位置（用于多线程不重叠显示）。

        Returns:
            ``{"inserted": n, "skipped": 0, "error": n}`` 统计结果。
        """
        # 初始化进度条与计数器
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
        trials_since_commit = 0  # 自上次提交以来累积的试验数

        # 创建数据库会话与各仓储实例
        init_db(cfg)
        with get_session_local()() as session:
            trials_repo = CDETrialRepository(session)
            drug_repo = CDETrialDrugRepository(session)
            inst_repo = CDETrialInstitutionRepository(session)
            inv_repo = CDETrialInvestigatorRepository(session)
            eth_repo = CDETrialEthicRepository(session)
            stats_repo = CDETrialStatisticRepository(session)
            # 统计计算所需查询的试验表列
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
            # 按索引范围分页查询已解析的试验记录
            rows = trials_repo.fetch_parsed_range(start_index, total, columns=_stats_columns)
            # 预加载当前批次的关联统计，避免每条试验重复访问 4 张明细表
            registration_numbers = [val(row.get("registration_number")) or "" for row in rows]
            drug_count_map = drug_repo.count_by_registration_numbers(registration_numbers)
            center_count_map = inst_repo.count_centers_by_registration_numbers(registration_numbers)
            pi_count_map = inv_repo.count_principal_by_registration_numbers(registration_numbers)
            approval_date_map = eth_repo.min_approval_date_by_registration_numbers(registration_numbers)
            # 逐条处理
            for r in rows:
                reg = val(r.get("registration_number"))
                # 无登记号的记录视为无效，计入错误
                if not reg:
                    error_trials += 1
                    pbar.update(1)
                    continue
                try:
                    # 调用核心统计计算方法
                    stats = StatisticsWorker._compute_statistics(
                        r,
                        drug_count_map=drug_count_map,
                        center_count_map=center_count_map,
                        pi_count_map=pi_count_map,
                        approval_date_map=approval_date_map,
                    )
                    # 将统计结果写入统计表（暂不提交，累积批量）
                    stats_repo.upsert_row(stats, commit=False)
                    success_trials += 1
                    trials_since_commit += 1
                    # 达到批量阈值时执行提交（带读写锁保护）
                    if trials_since_commit >= batch_size:
                        StatisticsWorker._commit_statistics_session(
                            session,
                            max_retries=cfg.db_max_retries,
                            retry_delay=cfg.db_retry_delay,
                        )
                        trials_since_commit = 0
                except Exception as e:
                    # 异常时回滚当前事务，重置计数器，记录错误日志
                    error_trials += 1
                    session.rollback()
                    trials_since_commit = 0
                    logger.exception("线程 {}: registration_number={} 处理失败: {}", process_id, reg, e)
                # 更新进度条显示当前处理的登记号（截取前 20 字符）
                pbar.set_postfix(注册号=reg[:20] if reg else "")
                pbar.update(1)

            # 提交剩余不足 batch_size 的尾部数据
            if trials_since_commit > 0:
                StatisticsWorker._commit_statistics_session(
                    session,
                    max_retries=cfg.db_max_retries,
                    retry_delay=cfg.db_retry_delay,
                )
            logger.info(
                "线程 {}: 范围 [{}-{}] 完成，成功试验={}，失败试验={}",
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
        """提交统计批次事务，带写锁与 database is locked 重试。

        多线程场景下 SQLite 同一时间只允许一个写事务，因此通过
        ``_STATISTICS_DB_WRITE_LOCK`` 串行化 commit 操作，并在遇到
        "database is locked" 错误时自动重试。
        """

        def _op() -> None:
            with _STATISTICS_DB_WRITE_LOCK:
                session.commit()

        retry_on_database_lock(
            _op,
            desc="commit cde_trial_statistic batch",
            max_retries=max_retries,
            retry_delay=retry_delay,
        )


if __name__ == "__main__":
    StatisticsWorker.main()

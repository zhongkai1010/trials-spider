"""CDE临床试验申办方名称收集 run 模块.

将 spider-cde-trial.db 的 cde_trial_sponsor 表按公司维度写入
trials-spider.db 的 trials_company_name 表。

流程：
1. 查源表记录总数
2. 按 split_tasks 划分序号区间
3. 多线程：OFFSET 分页读 cde_trial_sponsor LEFT JOIN cde_trial → 逐行组装并 upsert
"""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from sqlalchemy import func, select

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.str_utils import classify_name
from common.tqdm import create_tqdm
from databse import get_session_local, init_db, session_scope
from databse.models import CDETrial, CDETrialSponsor
from databse.repositories.trials_company_name import TrialsCompanyNameRepository
from databse.types import DatabaseConfig
from databse.utils import load_database_config


@dataclass
class CdeTrialCompanyConfig(DatabaseConfig):
    """[cde_trial] CDE临床试验申办方名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    cde_trial_db_path: str = ""


class CdeTrialCompanyWorker(BaseWorker):
    """CDE临床试验申办方名称收集 Worker。

    从 cde_trial_sponsor 按序号区间多线程分片读取，
    LEFT JOIN cde_trial 后逐行组装字段并 upsert 到 trials_company_name。
    """

    SECTION: ClassVar[str] = "cde_trial"

    def load_config(self) -> Any:
        """加载 [cde_trial] 和 [company] 配置节点.

        Returns:
            CdeTrialCompanyConfig 实例，含 thread_count / cde_trial_db_path 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde_trial"
        name = self.config.get(sec, "name", fallback="CDE临床试验申办方名称收集")
        filename = self.config.get(sec, "log_filename", fallback="company.cde_trial.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        cde_trial_db_path = self.config.get("company", "cde_trial_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  CDE临床试验数据库路径: %s", cde_trial_db_path)
        return CdeTrialCompanyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cde_trial_db_path=cde_trial_db_path,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        """Worker 主流程（5 步）.

        Returns:
            标准结果 dict，含 total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_trial_db_path = self.require_str(cfg.cde_trial_db_path, "cde_trial_db_path")

        with self.step(2, "获取 cde_trial_sponsor 记录总数"):
            try:
                init_db(DatabaseConfig(database_path=cde_trial_db_path))
                with get_session_local()() as session:
                    total_rows = session.execute(select(func.count()).select_from(CDETrialSponsor)).scalar() or 0
            except Exception as exc:
                raise DatabaseError(
                    "查询 cde_trial_sponsor 失败",
                    context={"cde_trial_db_path": cde_trial_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "按序号区间划分任务"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程读取并批量写入"):
            results = self._run_thread_collect(cfg, task_ranges, cde_trial_db_path)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_collect(
        self,
        cfg: CdeTrialCompanyConfig,
        task_ranges: List[Tuple[int, int]],
        cde_trial_db_path: str,
    ) -> List[Dict[str, int]]:
        """在线程池中提交各序号区间的 _process_range 任务.

        Args:
            cfg: worker 配置（含 database_path 写目标库）
            task_ranges: 序号区间列表，每项 (start_idx, end_idx)
            cde_trial_db_path: CDE临床试验源库路径

        Returns:
            各线程返回的 {inserted, skipped, error} 统计列表
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CdeTrialCompanyWorker._process_range,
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
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CdeTrialCompanyConfig,
        cde_trial_db_path: str,
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "CDE公司收集",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理单个序号区间：OFFSET 分页读 cde_trial_sponsor LEFT JOIN cde_trial → 逐行 upsert.

        Args:
            start_idx: 区间起始序号（含）
            end_idx: 区间结束序号（含）
            thread_id: 线程编号
            cfg: worker 配置
            cde_trial_db_path: CDE临床试验源库路径
            logger: 日志记录器
            position: tqdm 位置（多线程不重叠）
            worker_name: 进度条前缀名
            pbar_lock: tqdm 更新锁

        Returns:
            {inserted, skipped, error} 统计
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1

        try:
            with session_scope(cde_trial_db_path) as read_session, session_scope(cfg.database_path) as write_session:
                repo = TrialsCompanyNameRepository(write_session)
                rows = (
                    read_session.query(
                        CDETrialSponsor,
                        CDETrial.first_public_info_date,
                        CDETrial.drug_name,
                        CDETrial.professional_title,
                    )
                    .outerjoin(
                        CDETrial,
                        CDETrialSponsor.registration_number == CDETrial.registration_number,
                    )
                    .order_by(CDETrialSponsor.id)
                    .offset(start_idx)
                    .limit(limit)
                    .all()
                )
                pbar = create_tqdm(
                    total=len(rows),
                    desc=f"{worker_name}-线程{thread_id}[{start_idx}-{end_idx}]",
                    unit="条",
                    position=position,
                    leave=False,
                )
                for row_tuple in rows:
                    sponsor: CDETrialSponsor = row_tuple[0]
                    first_public_info_date = row_tuple[1]
                    drug_name = row_tuple[2]
                    professional_title = row_tuple[3]

                    institution_name = (sponsor.institution_name or "").strip()
                    if not institution_name:
                        stats["skipped"] += 1
                        with _lock:
                            pbar.update(1)
                        continue

                    event_summary_parts: List[str] = []
                    for val in (
                        sponsor.contact_name,
                        sponsor.contact_landline,
                        sponsor.contact_mobile,
                        sponsor.contact_email,
                        sponsor.contact_postal_address,
                        sponsor.contact_postal_code,
                        sponsor.registration_number,
                        first_public_info_date,
                        drug_name,
                        professional_title,
                    ):
                        s = (val or "").strip()
                        if s:
                            event_summary_parts.append(s)
                    event_summary = " | ".join(event_summary_parts)

                    event_date_val = str(first_public_info_date) if first_public_info_date is not None else None

                    repo.upsert(
                        name=institution_name,
                        third_party_id=str(sponsor.registration_number),
                        source="cde_trial_sponsor",
                        category=classify_name(institution_name),
                        event_date=event_date_val,
                        event_summary=event_summary,
                    )
                    stats["inserted"] += 1
                    with _lock:
                        pbar.update(1)
                with _lock:
                    pbar.close()
            logger.info(
                "  线程%s: 写入完成, inserted=%d skipped=%d",
                thread_id,
                stats["inserted"],
                stats["skipped"],
            )
        except Exception as exc:
            logger.error(
                "CDE_TRIAL_COMPANY 线程%s 处理失败: start=%d end=%d, error=%s",
                thread_id,
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        return stats

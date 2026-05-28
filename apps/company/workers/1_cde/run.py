"""CDE公司名称收集 run 模块.

将 spider-cde.db 的 cde_timeline_company 表按公司维度写入
trials-spider.db 的 trials_company_name 表。

流程：
1. 查源表记录总数
2. 按 split_tasks 划分序号区间
3. 多线程：OFFSET 分页读取 → 逐行组装 → 批量写入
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
from databse.models import CDETimelineCompany
from databse.repositories.trials_company_name import TrialsCompanyNameRepository
from databse.types import DatabaseConfig
from databse.utils import load_database_config


@dataclass
class CdeCompanyConfig(DatabaseConfig):
    """[cde] CDE公司名称收集配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    cde_db_path: str = ""


class CdeCompanyWorker(BaseWorker):
    """CDE公司名称收集 Worker。

    从 cde_timeline_company 按序号区间多线程分片读取，
    组装字段后批量写入 trials_company_name。
    """

    SECTION: ClassVar[str] = "cde"

    def load_config(self) -> Any:
        """加载 [cde] 和 [company] 配置节点.

        Returns:
            CdeCompanyConfig 实例，含 thread_count / cde_db_path 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cde"
        name = self.config.get(sec, "name", fallback="CDE公司名称收集")
        filename = self.config.get(sec, "log_filename", fallback="company.cde.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        cde_db_path = self.config.get("company", "cde_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  CDE 数据库路径: %s", cde_db_path)
        return CdeCompanyConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cde_db_path=cde_db_path,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        """Worker 主流程（5 步）.

        Returns:
            标准结果 dict，含 total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            cde_db_path = self.require_str(cfg.cde_db_path, "cde_db_path")

        with self.step(2, "获取 cde_timeline_company 记录总数"):
            try:
                init_db(DatabaseConfig(database_path=cde_db_path))
                with get_session_local()() as session:
                    total_rows = session.execute(select(func.count()).select_from(CDETimelineCompany)).scalar() or 0
            except Exception as exc:
                raise DatabaseError(
                    "查询 cde_timeline_company 失败",
                    context={"cde_db_path": cde_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "按序号区间划分任务"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程读取并批量写入"):
            results = self._run_thread_collect(cfg, task_ranges, cde_db_path)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_collect(
        self,
        cfg: CdeCompanyConfig,
        task_ranges: List[Tuple[int, int]],
        cde_db_path: str,
    ) -> List[Dict[str, int]]:
        """在线程池中提交各序号区间的 _process_range 任务.

        Args:
            cfg: worker 配置（含 database_path 写目标库）
            task_ranges: 序号区间列表，每项 (start_idx, end_idx)
            cde_db_path: CDE 源库路径

        Returns:
            各线程返回的 {inserted, skipped, error} 统计列表
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CdeCompanyWorker._process_range,
                start,
                end,
                idx,
                cfg,
                cde_db_path,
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
        cfg: CdeCompanyConfig,
        cde_db_path: str,
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "CDE公司收集",
        pbar_lock: threading.Lock | None = None,
    ) -> Dict[str, int]:
        """处理单个序号区间：OFFSET 分页读源表 → 逐行组装并 upsert 到目标库.

        Args:
            start_idx: 区间起始序号（含）
            end_idx: 区间结束序号（含）
            thread_id: 线程编号
            cfg: worker 配置
            cde_db_path: CDE 源库路径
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
            with session_scope(cde_db_path) as read_session, session_scope(cfg.database_path) as write_session:
                repo = TrialsCompanyNameRepository(write_session)
                rows = (
                    read_session.query(CDETimelineCompany)
                    .order_by(CDETimelineCompany.id)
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
                for row in rows:
                    company_name = (row.company_name or "").strip()
                    if not company_name:
                        stats["skipped"] += 1
                        with _lock:
                            pbar.update(1)
                        continue

                    vals = (
                        row.event_date,
                        row.event_type,
                        row.drug_name,
                        row.accept_id,
                    )
                    summary_parts = [str(x) for x in vals if x is not None and str(x)]
                    event_summary = " | ".join(summary_parts)

                    repo.upsert(
                        name=company_name,
                        third_party_id=str(row.source_id),
                        source=str(row.source_table),
                        category=classify_name(company_name),
                        event_date=str(row.event_date) if row.event_date is not None else None,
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
                "CDE_COMPANY 线程%s 处理失败: start=%d end=%d, error=%s",
                thread_id,
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        return stats

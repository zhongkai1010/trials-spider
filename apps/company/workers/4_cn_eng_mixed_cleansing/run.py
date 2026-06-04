"""中英混合公司名称清洗 run 模块.

对 trials_company_name 中 category=cn_eng_mixed 的记录
进行 clean_name 后处理，调用 utils.name_cn_eng_mixed 清洗逻辑。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.str_utils import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import TrialCompanyName
from database.repositories.trials_company_name import TrialsCompanyNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.name_cn_eng_mixed import clean_cn_eng_mixed_name

_CATEGORY = "cn_eng_mixed"
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class CnEngMixedCleansingConfig(DatabaseConfig):
    """[cn_eng_mixed_cleansing] 中英混合公司名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8


class CnEngMixedCleansingWorker(BaseWorker):
    """中英混合公司名称清洗 Worker。"""

    SECTION: ClassVar[str] = "cn_eng_mixed_cleansing"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_eng_mixed_cleansing"
        name = self.config.get(sec, "name", fallback="中英混合申办方名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="company.cn_eng_mixed_cleansing.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  并发线程数: %d", max(1, thread_count))
        return CnEngMixedCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_company_name 中 category=cn_eng_mixed 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsCompanyNameRepository(session).count_candidates(category=_CATEGORY, is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询中英混合公司名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CnEngMixedCleansingConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CnEngMixedCleansingWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _clean_one_entity(row: TrialCompanyName, logger: Logger) -> _RecordOutcome:
        """清洗单条 ORM 记录：有变更则直接改实体属性（不立即 commit）."""
        record_id = int(getattr(row, "id") or 0)
        old_clean_name = str(getattr(row, "clean_name") or "")

        # 空名无需处理
        if not old_clean_name.strip():
            return "skipped"

        try:
            new_clean_name = clean_cn_eng_mixed_name(old_clean_name)
            new_category = classify_name(new_clean_name)
            old_category = str(getattr(row, "category") or "")

            if new_clean_name == old_clean_name and new_category == old_category:
                return "skipped"

            # 直接改 session 内实体，等区间结束后统一 commit
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            return "inserted"
        except Exception as exc:
            logger.error(
                "CN_ENG_MIXED 处理失败: id=%s, clean_name=%s, error=%s",
                record_id,
                old_clean_name,
                exc,
                exc_info=True,
            )
            return "error"

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CnEngMixedCleansingConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "中英混合清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            # session_scope 退出时统一 commit，替代逐条 update + commit
            with session_scope(cfg.database_path) as session:
                repo = TrialsCompanyNameRepository(session)
                # 一次查询拿到 ORM 实体，避免 update 时再 SELECT
                entities = repo.fetch_candidate_entities_range(start_idx, total, category=_CATEGORY, is_manual=0)

                for row in entities:
                    outcome = CnEngMixedCleansingWorker._clean_one_entity(row, logger)
                    stats[outcome] += 1
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "CN_ENG_MIXED 子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    CnEngMixedCleansingWorker.main()

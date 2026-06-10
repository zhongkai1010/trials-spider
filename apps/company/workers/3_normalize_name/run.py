"""公司名称规范化 run 模块.

对 trials_company_name 中的非手动记录进行基础规范化处理：
繁简转换、符号归一、全半角转换、空白折叠、小写化，并刷新 category。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.str_utils import (
    collapse_whitespace,
    fullwidth_to_halfwidth,
    replace_symbols_with_space,
    to_lowercase,
    traditional_to_simplified,
)
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import TrialCompanyName
from database.repositories.trials_company_name import TrialsCompanyNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] 公司名称规范化配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    # SQLite 写操作会争抢写锁；默认 8 线程通常比盲目拉高更稳。
    thread_count: int = 8


class NormalizeNameWorker(BaseWorker):
    """公司名称规范化 Worker."""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> Any:
        """加载 [normalize_name] 节点及数据库配置."""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "normalize_name"
        name = self.config.get(sec, "name", fallback="申办方名称规范化")
        log_filename = self.config.get(sec, "log_filename", fallback="company.normalize_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return NormalizeNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行名称规范化并汇总统计."""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_company_name 中所有待处理记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsCompanyNameRepository(session)
                    total_rows = repo.count_all_non_manual()
                    id_bounds = repo.get_non_manual_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "查询公司记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(3, "划分 id 任务范围"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按 id 范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: NormalizeNameConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """将 id 范围任务提交到线程池并行处理."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start_id, end_id = rng
            return executor.submit(
                NormalizeNameWorker._process_range,
                start_id,
                end_id,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _normalize_name(text: str) -> str:
        """统一规范化名称（繁简、符号、全半角、空白、大小写）."""
        result = traditional_to_simplified(text)
        result = replace_symbols_with_space(result)
        result = fullwidth_to_halfwidth(result)
        result = collapse_whitespace(result)
        result = to_lowercase(result)
        return result.strip()

    @staticmethod
    def _normalize_one_entity(
        row: TrialCompanyName,
        logger: Logger,
    ) -> _RecordOutcome:
        """规范化单条 ORM 记录：有变更则直接改实体属性，不立即 commit."""
        record_id = int(getattr(row, "id") or 0)
        old_clean_name = str(getattr(row, "clean_name") or "")

        if not old_clean_name.strip():
            return "skipped"

        try:
            new_clean_name = NormalizeNameWorker._normalize_name(old_clean_name)
            new_category = classify_name(new_clean_name)
            old_category = str(getattr(row, "category") or "")

            if new_clean_name == old_clean_name and new_category == old_category:
                return "skipped"

            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            return "inserted"
        except Exception as exc:
            logger.exception("NORMALIZE 处理失败: id={}, name={}, error={}", record_id, getattr(row, "name", ""), exc)
            return "error"

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: NormalizeNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "名称规范化",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """子线程：按 id 范围小批量读取、规范化并提交."""
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_id - start_id + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        last_id = start_id - 1

        try:
            while last_id < end_id:
                with session_scope(cfg) as session:
                    repo = TrialsCompanyNameRepository(session)
                    entities = repo.fetch_non_manual_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not entities:
                        break
                    for row in entities:
                        last_id = int(getattr(row, "id") or last_id)
                        outcome = NormalizeNameWorker._normalize_one_entity(row, logger)
                        stats[outcome] += 1
                        with _lock:
                            pbar.update(1)
                    session.flush()
                if len(entities) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("NORMALIZE 子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()

        return stats


if __name__ == "__main__":
    NormalizeNameWorker.main()

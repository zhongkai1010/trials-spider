"""公司名称规范化 run 模块.

对 trials_company_name 中的原始名称进行规范化处理，
统一格式、去除无关字符，并将规范化结果写入 clean_name。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.str_utils import (
    classify_name,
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

# 单条记录处理结果
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] 公司名称规范化配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    # SQLite 写操作串行，线程过多会争抢写锁；8 线程通常比 20 更稳
    thread_count: int = 8


class NormalizeNameWorker(BaseWorker):
    """公司名称规范化 Worker。"""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> Any:
        """加载 [normalize_name] 节点及数据库配置."""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "normalize_name"
        name = self.config.get(sec, "name", fallback="申办方名称规范化")
        log_filename = self.config.get(sec, "log_filename", fallback="company.normalize_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        # 默认 8：减少多线程写锁竞争（可在 config.ini 覆盖）
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  并发线程数: %d", max(1, thread_count))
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
                    total_rows = TrialsCompanyNameRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "查询公司记录总数失败",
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
        cfg: NormalizeNameConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """将任务区间提交到线程池并行处理."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                NormalizeNameWorker._process_range,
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
    def _normalize_name(text: str) -> str:
        """统一规范化名称（繁简、符号、全半角、空白、大小写）.

        Args:
            text: 原始 clean_name

        Returns:
            规范化后的名称
        """
        # region 1. 繁体 → 简体
        result = traditional_to_simplified(text)
        # endregion

        # region 2. 符号与全半角、空白、大小写
        result = replace_symbols_with_space(result)
        result = fullwidth_to_halfwidth(result)
        result = collapse_whitespace(result)
        result = to_lowercase(result)
        # endregion

        return result.strip()

    @staticmethod
    def _normalize_one_entity(
        row: TrialCompanyName,
        logger: Logger,
    ) -> _RecordOutcome:
        """规范化单条 ORM 记录：有变更则直接改实体属性（不立即 commit）.

        Args:
            row: 已加载的 ``TrialCompanyName`` 实体
            logger: 线程日志记录器

        Returns:
            ``inserted`` 有变更；``skipped`` 无变更或空名；``error`` 处理异常
        """
        record_id = int(getattr(row, "id") or 0)
        old_clean_name = str(getattr(row, "clean_name") or "")

        # 空名无需处理
        if not old_clean_name.strip():
            return "skipped"

        try:
            new_clean_name = NormalizeNameWorker._normalize_name(old_clean_name)
            new_category = classify_name(new_clean_name)
            old_category = str(getattr(row, "category") or "")

            # clean_name 与 category 均未变则跳过；category 规则变更后需能仅靠重跑刷新分类
            if new_clean_name == old_clean_name and new_category == old_category:
                return "skipped"

            # 直接改 session 内实体，等区间结束后统一 commit
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            return "inserted"
        except Exception as exc:
            logger.error(
                "NORMALIZE 处理失败: id=%s, name=%s, error=%s",
                record_id,
                getattr(row, "name", ""),
                exc,
                exc_info=True,
            )
            return "error"

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: NormalizeNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "名称规范化",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """子线程：拉取区间内 ORM 实体，内存中规范化，区间末统一提交.

        Args:
            start_idx: 区间起始偏移（含，从 0 开始）
            end_idx: 区间结束偏移（含）
            thread_id: 线程编号
            cfg: Worker 配置
            logger: 日志记录器
            position: tqdm 进度条行号
            worker_name: 进度条描述前缀
            pbar_lock: 多线程更新进度条时的锁

        Returns:
            本线程 inserted / skipped / error 计数
        """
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
                entities = repo.fetch_non_manual_entities_range(start_idx, total)

                for row in entities:
                    # 1. 规范化名称
                    outcome = NormalizeNameWorker._normalize_one_entity(row, logger)
                    # 2. 分类名称
                    stats[outcome] += 1
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "NORMALIZE 子线程处理失败: start=%d end=%d, error=%s",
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
    NormalizeNameWorker.main()

"""药品名称规范化 run 模块.

对 trials_drug_name 中的原始名称进行规范化处理，
统一格式、去除无关字符，并将规范化结果写入 clean_name。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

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
from database.repositories.trials_drug_name import TrialsDrugNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] 药品名称规范化配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class NormalizeNameWorker(BaseWorker):
    """药品名称规范化 Worker。"""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> Any:
        """加载 [normalize_name] 配置节点.

        Returns:
            NormalizeNameConfig 实例
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "normalize_name"
        name = self.config.get(sec, "name", fallback="药品名称规范化")
        log_filename = self.config.get(sec, "log_filename", fallback="drug.normalize_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
        return NormalizeNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """Worker 主流程（5 步）.

        Returns:
            标准结果 dict，含 total / inserted / skipped / error
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_drug_name 中所有待处理记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsDrugNameRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "查询药品记录总数失败",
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
        """在线程池中提交各序号区间的 _process_range 任务.

        Args:
            cfg: worker 配置
            task_ranges: 序号区间列表

        Returns:
            各线程返回的 {inserted, skipped, error} 统计列表
        """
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
        """处理单个序号区间：读取 clean_name → 规范化 → 回写.

        Args:
            start_idx: 区间起始序号（含）
            end_idx: 区间结束序号（含）
            thread_id: 线程编号
            cfg: worker 配置
            logger: 日志记录器
            position: tqdm 位置
            worker_name: 进度条前缀名
            pbar_lock: tqdm 更新锁

        Returns:
            {inserted, skipped, error} 统计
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
            with session_scope(cfg.database_path) as session:
                repo = TrialsDrugNameRepository(session)
                rows = repo.fetch_all_non_manual_range(start_idx, total)
                for row in rows:
                    try:
                        record_id = int(row.get("id") or 0)
                        old_clean_name = str(row.get("clean_name") or "")
                        new_clean_name = NormalizeNameWorker._normalize_name(old_clean_name)
                        if new_clean_name != old_clean_name:
                            new_category = classify_name(new_clean_name)
                            repo.update_clean_name_and_category(record_id, new_clean_name, new_category)
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "NORMALIZE 处理失败: id=%s, name=%s, error=%s",
                            row.get("id"),
                            row.get("name"),
                            exc,
                            exc_info=True,
                        )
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

    @staticmethod
    def _normalize_name(text: str) -> str:
        """统一规范化药品名称.

        处理流程:
        1. 繁体 → 简体
        2. 标点符号 → 空格
        3. 全角 → 半角（字母、数字、符号）
        4. 合并连续空白
        5. 英文 → 小写

        Args:
            text: 原始 clean_name

        Returns:
            规范化后的 clean_name
        """
        # 繁体 → 简体
        result = traditional_to_simplified(text)
        # 标点符号 → 空格
        result = replace_symbols_with_space(result)
        # 全角 → 半角（字母、数字、符号）
        result = fullwidth_to_halfwidth(result)
        # 合并连续空白
        result = collapse_whitespace(result)
        # 英文 → 小写
        result = to_lowercase(result)
        return result.strip()


if __name__ == "__main__":
    NormalizeNameWorker.main()

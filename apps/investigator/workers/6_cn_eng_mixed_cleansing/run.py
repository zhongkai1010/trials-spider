"""中英混合研究者名称清洗 run 模块."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.investigator.utils.name import normalize_name
from apps.investigator.utils.name_cn_eng_mixed import clean_cn_eng_mixed_name
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.investigator.trials_investigator_project import TrialsInvestigatorProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_CATEGORY_CN_ENG_MIXED = "cn_eng_mixed"


@dataclass
class CnEngMixedCleansingConfig(DatabaseConfig):
    """[cn_eng_mixed_cleansing] 中英混合研究者名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8
    batch_size: int = 500


class CnEngMixedCleansingWorker(BaseWorker):
    """中英混合研究者名称清洗 Worker。"""

    SECTION: ClassVar[str] = "cn_eng_mixed_cleansing"

    def load_config(self) -> CnEngMixedCleansingConfig:
        """加载 cn_eng_mixed_cleansing 节点配置.

        Returns:
            解析后的 CnEngMixedCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="中英混合研究者名称清洗")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.cn_eng_mixed_cleansing.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=8)
        batch_size = self.config.getint(self.section, "batch_size", fallback=500)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  主库路径: {}", db_cfg.database_path)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return CnEngMixedCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取 cn_eng_mixed 记录，清洗 clean_name 并按结果刷新 category."""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, f"统计 trials_investigator_project（category = {_CATEGORY_CN_ENG_MIXED}）"):
            try:
                with session_scope(cfg) as session:
                    repo = TrialsInvestigatorProjectRepository(session)
                    total = repo.count_candidates(
                        category=_CATEGORY_CN_ENG_MIXED,
                        is_manual=0,
                    )
                    bounds = repo.get_candidate_id_bounds(category=_CATEGORY_CN_ENG_MIXED, is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询中英混合研究者名称记录失败",
                    context={"database_path": database_path, "category": _CATEGORY_CN_ENG_MIXED},
                    cause=exc,
                ) from exc
            self.logger.info("  符合条件记录总数: {}", total)
            if total <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "按 id 窗口多线程清洗 clean_name 并刷新 category"):
            try:
                if not bounds:
                    return self.empty_result(ok=True)
                min_id, max_id = bounds
                task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
                stats = self.aggregate_thread_results(self._run_thread_on_id_ranges(cfg, task_ranges, self.logger, self.worker_name))
            except Exception as exc:
                self.logger.exception("  批量处理失败: {}", exc)
                return self.make_result(total, 0, 0, total)
            self.logger.info("  本步实际遍历: {} 条", stats["inserted"] + stats["skipped"] + stats["error"])

        with self.step(4, "汇总结果", end_division=False):
            processed_total = stats["inserted"] + stats["skipped"] + stats["error"]

        return self.make_result(
            processed_total,
            stats["inserted"],
            stats["skipped"],
            stats["error"],
        )

    def _run_thread_on_id_ranges(
        self,
        cfg: CnEngMixedCleansingConfig,
        task_ranges: list[tuple[int, int]],
        logger: Logger,
        worker_name: str = "中英混合研究者名称清洗",
    ) -> list[dict[str, int]]:
        """按 id 区间提交清洗任务，避免一次性加载全部候选记录。"""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start_id, end_id = rng
            return executor.submit(
                CnEngMixedCleansingWorker._process_id_range,
                start_id,
                end_id,
                idx,
                cfg,
                logger,
                worker_name,
                idx - 1,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_id_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: CnEngMixedCleansingConfig,
        logger: Logger,
        worker_name: str = "中英混合研究者名称清洗",
        position: int = 0,
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """按 id keyset 小批读取并清洗 clean_name/category。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        pbar = create_tqdm(
            total=max(0, end_id - start_id + 1),
            desc=f"{worker_name}-线程{thread_id}[{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            with session_scope(cfg) as session:
                names_repo = TrialsInvestigatorProjectRepository(session)
                after_id = start_id - 1
                while True:
                    # 使用 keyset 小批读取当前 id 段，避免 OFFSET 在大表上反复扫描
                    rows = names_repo.fetch_candidate_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=after_id,
                        limit=cfg.batch_size,
                        category=_CATEGORY_CN_ENG_MIXED,
                        is_manual=0,
                    )
                    if not rows:
                        break
                    for row in rows:
                        after_id = max(after_id, int(getattr(row, "id") or after_id))
                        try:
                            old_clean_name = normalize_name(str(getattr(row, "clean_name", None) or getattr(row, "name", None) or "").strip())
                            if not old_clean_name:
                                stats["skipped"] += 1
                                with _lock:
                                    pbar.update(1)
                                continue
                            old_category = str(getattr(row, "category", None) or "")
                            new_clean_name = clean_cn_eng_mixed_name(old_clean_name)
                            new_category = classify_name(new_clean_name)
                            if new_clean_name == old_clean_name and new_category == old_category:
                                stats["skipped"] += 1
                            else:
                                setattr(row, "clean_name", new_clean_name)
                                setattr(row, "category", new_category)
                                stats["inserted"] += 1
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception("  同步 clean_name/category 失败 id={}: {}", getattr(row, "id", None), exc)
                        with _lock:
                            pbar.update(1)
                    # 批量提交保护：失败时记录该批错误并继续后续批次，避免整批丢失。
                    try:
                        session.commit()
                    except Exception as exc:
                        stats["error"] += len(rows)
                        logger.exception(
                            "CN_ENG_MIXED 批量提交失败: start_id={} end_id={} after_id={} batch_size={} error={}",
                            start_id,
                            end_id,
                            after_id,
                            len(rows),
                            exc,
                        )
        except Exception as exc:
            logger.exception("  批量同步 clean_name/category 失败: {}", exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()

        return stats


if __name__ == "__main__":
    CnEngMixedCleansingWorker.main()

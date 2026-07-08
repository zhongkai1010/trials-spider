"""中英混合伦理委员会名称清洗 run 模块.

对 trials_ethic_committee_approval 中 category=cn_eng_mixed 的记录
进行 clean_name 后处理，去除冗余空格、统一括号等。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.ethic.utils.name_cn_eng_mixed import clean_cn_eng_mixed_name
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.ethic.trials_ethic_committee_approval import TrialsEthicCommitteeApprovalRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_CATEGORY = "cn_eng_mixed"


def _split_items(items: list[int], parts: int) -> list[list[int]]:
    """将 ID 列表按线程数均匀切分。"""
    if not items:
        return []
    parts = max(1, parts)
    chunk_size = max(1, (len(items) + parts - 1) // parts)
    return [items[start : start + chunk_size] for start in range(0, len(items), chunk_size)]


@dataclass
class CnEngMixedCleansingConfig(DatabaseConfig):
    """[cn_eng_mixed_cleansing] 中英混合伦理委员会名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class CnEngMixedCleansingWorker(BaseWorker):
    """中英混合伦理委员会名称清洗 Worker。"""

    SECTION: ClassVar[str] = "cn_eng_mixed_cleansing"

    def load_config(self) -> CnEngMixedCleansingConfig:
        """加载 [cn_eng_mixed_cleansing] 配置.

        Returns:
            解析后的 CnEngMixedCleansingConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="中英混合伦理委员会名称清洗")
        log_filename = self.config.get(self.section, "log_filename", fallback="ethic.cn_eng_mixed_cleansing.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return CnEngMixedCleansingConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        # ── 数据流：trials_ethic_committee_approval.category=cn_eng_mixed ──
        #  对每条记录的 clean_name 做清洗（去冗余空格/括号等），
        #  仅当 clean_name 有变化时写回。
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")

        with self.step(2, "获取 trials_ethic_committee_approval 中 category=cn_eng_mixed 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsEthicCommitteeApprovalRepository(session).count_candidates(category=_CATEGORY, is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询中英混合伦理委员会名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            try:
                with get_session_local()() as session:
                    candidate_ids = TrialsEthicCommitteeApprovalRepository(session).fetch_candidate_ids(category=_CATEGORY, is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询中英混合伦理委员会名称 ID 列表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            task_ranges = _split_items(candidate_ids, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CnEngMixedCleansingConfig,
        task_ranges: list[list[int]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            return executor.submit(
                CnEngMixedCleansingWorker._process_range,
                rng,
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
        candidate_ids: list[int],
        thread_id: int,
        cfg: CnEngMixedCleansingConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "中英混合清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        # ── 单线程清洗指定索引区间的 cn_eng_mixed 记录 ──
        #  从汇总表按区间读取候选记录，调用 clean_cn_eng_mixed_name 清洗，
        #  仅当 clean_name 有变化时写回。
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = len(candidate_ids)
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{total}条]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            with session_scope(cfg) as session:
                repo = TrialsEthicCommitteeApprovalRepository(session)
                rows = repo.fetch_by_ids(candidate_ids)
                updates: list[dict[str, Any]] = []
                for row in rows:
                    try:
                        record_id = int(row.get("id") or 0)
                        old_clean_name = str(row.get("clean_name") or "")
                        if not old_clean_name.strip():
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        # 清洗 clean_name
                        # 仅当 clean_name 有变化时写回
                        new_clean_name = clean_cn_eng_mixed_name(old_clean_name)
                        if new_clean_name != old_clean_name:
                            new_category = classify_name(new_clean_name)
                            updates.append({"id": record_id, "clean_name": new_clean_name, "category": new_category})
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception(
                            "CN_ENG_MIXED 处理失败: id={}, clean_name={}, error={}",
                            row.get("id"),
                            row.get("clean_name"),
                            exc,
                        )
                    with _lock:
                        pbar.update(1)
                # 批量提交保护：失败时记录该批错误并继续，避免整批丢失。
                try:
                    repo.batch_update_clean_name_and_category(updates)
                except Exception as exc:
                    stats["error"] += len(updates)
                    logger.exception(
                        "CN_ENG_MIXED 批量提交失败: thread={} batch_size={} error={}",
                        thread_id,
                        len(updates),
                        exc,
                    )
        except Exception as exc:
            logger.exception("CN_ENG_MIXED 子线程处理失败: rows={}, error={}", total, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    CnEngMixedCleansingWorker.main()

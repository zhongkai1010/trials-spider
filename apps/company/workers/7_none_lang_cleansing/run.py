"""无语言信息公司名称清洗 run 模块.

对 trials_company_event 中 category=none_lang 的记录
进行 clean_name 后处理（统一写回空字符串）。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.name_classify import classify_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import TrialCompanyEvent
from database.repositories.trials_company_event import TrialsCompanyEventRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_CATEGORY = "none_lang"
_BATCH_SIZE = 1000
_RecordOutcome = Literal["inserted", "skipped", "error"]


def _clean_none_lang_name(text: str | None) -> str:
    """无语言申办方名称清洗：统一写回空字符串.

    category=none_lang 记录不保留原始文本，便于后续按空名重算分类或人工处理。
    原实现位于 ``apps/company/utils/name_none_lang.py``，因函数体仅 ``return ""``，
    内联到本模块以减少无意义文件。

    Args:
        text: 输入名称（当前实现忽略具体取值）。

    Returns:
        空字符串 ``""``。
    """
    _ = text
    return ""


@dataclass
class NoneLangCleansingConfig(DatabaseConfig):
    """[none_lang_cleansing] 无语言信息名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8


class NoneLangCleansingWorker(BaseWorker):
    """无语言信息公司名称清洗 Worker。

    统计口径说明：清洗 Worker（4-7）的 ``inserted`` 字段语义为"已变更/已更新"的记录数
    （实际执行 UPDATE 而非 INSERT），与 1_cde/2_cde_trial 的"新插入"含义不同。
    """

    SECTION: ClassVar[str] = "none_lang_cleansing"

    def load_config(self) -> Any:
        """加载 [none_lang_cleansing] 配置节点.

        Returns:
            NoneLangCleansingConfig 实例，含 thread_count 等字段
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="无语言信息名称清洗")
        log_filename = self.config.get(self.section, "log_filename", fallback="company.none_lang_cleansing.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return NoneLangCleansingConfig(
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

        with self.step(2, "获取 trials_company_event 中 category=none_lang 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsCompanyEventRepository(session).count_candidates(category=_CATEGORY, is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询无语言信息名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分 id 任务范围"):
            with get_session_local()() as session:
                id_bounds = TrialsCompanyEventRepository(session).get_candidate_id_bounds(category=_CATEGORY, is_manual=0)
            if id_bounds is None:
                return self.empty_result(ok=True)
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: NoneLangCleansingConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                NoneLangCleansingWorker._process_range,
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
    def _clean_one_entity(row: TrialCompanyEvent, logger: Logger) -> _RecordOutcome:
        """清洗单条 ORM 记录：有变更则更新 clean_name 与 category（不立即 commit）.

        统一 category 更新策略：清洗可能改变名称语言组成，因此与 4/5/6 保持一致，
        清洗后用 classify_name 重算 category（none_lang 清洗返回空串，category 会变更为 none_lang）。
        """
        record_id = int(getattr(row, "id") or 0)
        old_clean_name = str(getattr(row, "clean_name") or "")

        if not old_clean_name.strip():
            return "skipped"

        try:
            new_clean_name = _clean_none_lang_name(old_clean_name)
            new_category = classify_name(new_clean_name)
            old_category = str(getattr(row, "category") or "")

            if new_clean_name == old_clean_name and new_category == old_category:
                return "skipped"

            # 直接改 session 内实体，等区间结束后统一 commit
            setattr(row, "clean_name", new_clean_name)
            setattr(row, "category", new_category)
            return "inserted"
        except Exception as exc:
            logger.exception("NONE_LANG 处理失败: id={}, clean_name={}, error={}", record_id, old_clean_name, exc)
            return "error"

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: NoneLangCleansingConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "无语言清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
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
            # keyset 分页循环：每批拉取 _BATCH_SIZE 条，直到区间末尾或无更多数据
            while last_id < end_id:
                with session_scope(cfg) as session:
                    repo = TrialsCompanyEventRepository(session)
                    # 按 after_id 游标拉取本批待清洗实体（避免 OFFSET 性能问题）
                    entities = repo.fetch_candidate_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                        category=_CATEGORY,
                        is_manual=0,
                    )
                    if not entities:
                        break
                    # 逐条清洗并累加统计，last_id 随游标推进
                    for row in entities:
                        last_id = int(getattr(row, "id") or last_id)
                        outcome = NoneLangCleansingWorker._clean_one_entity(row, logger)
                        stats[outcome] += 1
                        with _lock:
                            pbar.update(1)
                    # 批内 flush 但不 commit，由 session_scope 退出时统一提交
                    session.flush()
                # 拉取量不足一批说明区间已到末尾，提前退出
                if len(entities) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("NONE_LANG 子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    NoneLangCleansingWorker.main()

"""申办方 aliases 中文匹配 run 模块.

对 ``trials_company_event`` 中 ``is_manual=0`` 的记录按 id 区间多线程处理：
预加载 ``trials_company`` 并展开 ``aliases`` 索引，若记录的原始 ``name`` 与某标准企业的
``aliases`` 完全相等，则将标准企业字段回写至 ``trials_company_event``；
仅当命中的 ``trials_company.is_manual=1`` 时，才将 ``trials_company_event.is_manual`` 置 1。

统计口径:
    - inserted: alias 命中并成功回写
    - skipped:  无 name / 未命中 aliases
    - error:    DB 或处理异常
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from apps.company.utils.cn_match_alias import apply_company_alias_match_to_entity, build_alias_index_for_cn_match
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import TrialCompanyEvent
from database.repositories.company.trials_company import TrialCompanyRepository
from database.repositories.company.trials_company_event import TrialsCompanyEventRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class CnMatchConfig(DatabaseConfig):
    """[cn_match] 申办方 aliases 中文匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8


class CnMatchWorker(BaseWorker):
    """申办方 aliases 中文匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置.

        Returns:
            解析后的 CnMatchConfig 实例
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="申办方 aliases 中文匹配")
        log_filename = self.config.get(self.section, "log_filename", fallback="company.cn_match.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return CnMatchConfig(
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
            init_db(cfg)

        with self.step(2, "预加载 trials_company aliases 索引"):
            alias_index: dict[str, dict[str, Any]] = {}
            try:
                with get_session_local()() as session:
                    alias_rows = TrialCompanyRepository(session).fetch_all_for_alias_cn_match()
                alias_index = build_alias_index_for_cn_match(alias_rows)
                self.logger.info("  标准企业 aliases 展开条数: {}", len(alias_rows))
                self.logger.info("  alias 去重索引键数: {}", len(alias_index))
            except Exception as exc:
                raise DatabaseError(
                    "加载标准企业 aliases 索引失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            if not alias_index:
                self.logger.warning("  标准企业 aliases 索引为空，跳过处理")
                return self.empty_result(ok=True)

        with self.step(3, "获取 trials_company_event 候选记录总数（is_manual=0）"):
            try:
                with get_session_local()() as session:
                    repo = TrialsCompanyEventRepository(session)
                    total_rows = repo.count_all_non_manual()
                    id_bounds = repo.get_non_manual_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0 or id_bounds is None:
                return self.empty_result(ok=True)

        with self.step(4, "划分 id 任务范围"):
            min_id, max_id = id_bounds
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程按 id 区间处理"):
            results = self._run_thread_fetch(cfg, task_ranges, alias_index)

        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)

        return self.make_result(total_rows, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CnMatchConfig,
        task_ranges: list[tuple[int, int]],
        alias_index: Mapping[str, dict[str, Any]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CnMatchWorker._process_range,
                start,
                end,
                idx,
                cfg,
                alias_index,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _match_one_entity(
        row: TrialCompanyEvent,
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
    ) -> _RecordOutcome:
        """匹配单条 ORM 记录：name 完全命中 alias 则改实体属性（不立即 commit）."""
        record_id = int(getattr(row, "id") or 0)
        name = str(getattr(row, "name") or "").strip()
        if not name:
            return "skipped"

        # 仅做完全相等匹配：trials_company_event.name == trials_company.aliases 中某一项
        standard_row = alias_index.get(name)
        if not standard_row:
            return "skipped"

        try:
            if apply_company_alias_match_to_entity(row, standard_row):
                return "inserted"
            return "skipped"
        except Exception as exc:
            logger.exception(
                "CN_MATCH 处理失败: id={}, name={}, error={}",
                record_id,
                name,
                exc,
            )
            return "error"

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: CnMatchConfig,
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "中文匹配",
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
                    # keyset 分页拉取 is_manual=0，避免 OFFSET 与处理中状态变化导致跳页
                    entities = repo.fetch_non_manual_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not entities:
                        break
                    # 逐条匹配 alias 并回写，last_id 随游标推进
                    for row in entities:
                        last_id = int(getattr(row, "id") or last_id)
                        outcome = CnMatchWorker._match_one_entity(row, alias_index, logger)
                        stats[outcome] += 1
                        with _lock:
                            pbar.update(1)
                    # 批内 flush 但不 commit，由 session_scope 退出时统一提交
                    session.flush()
                # 拉取量不足一批说明区间已到末尾，提前退出
                if len(entities) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("CN_MATCH 子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    CnMatchWorker.main()

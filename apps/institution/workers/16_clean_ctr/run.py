"""CTR 试验机构与研究者数据清洗 run 模块.

对 spider-ctr.db 中 ``ctr_trial_institution`` 和 ``ctr_trial_investigator`` 表
按 ``institution_name`` 匹配 ``trials_institution.aliases``：
命中则写入标准 ``institution_clean_name``，未命中则置 ``institution_clean_name`` 为空字符串。

统计口径:
    - inserted: ``institution_clean_name`` 发生变更
    - skipped:  计算结果与当前值一致
    - error:    DB 或处理异常
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from apps.cde.utils.timeline_clean import resolve_clean_name_from_alias
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import CTRTrialInstitution, CTRTrialInvestigator
from database.repositories.chictr.ctr_trial_institution import CTRTrialInstitutionRepository
from database.repositories.chictr.ctr_trial_investigator import CTRTrialInvestigatorRepository
from database.repositories.institution.trials_institution import TrialInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000
_RecordOutcome = Literal["inserted", "skipped", "error"]
_MatchFn = Callable[[Any, Mapping[str, dict[str, Any]], Logger], _RecordOutcome]


@dataclass
class CleanCtrConfig(DatabaseConfig):
    """[clean_ctr] CTR 试验数据清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 4


class CleanCtrWorker(BaseWorker):
    """CTR 试验数据清洗 Worker：回写 ctr_trial_institution 和 ctr_trial_investigator 表的 institution_clean_name."""

    SECTION: ClassVar[str] = "clean_ctr"

    # region 顶层：配置加载
    def load_config(self) -> Any:
        """加载 clean_ctr 节点配置.

        Returns:
            解析后的 CleanCtrConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="CTR试验数据清洗")
        log_filename = self.config.get(self.section, "log_filename", fallback="institution.clean_ctr.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=4)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return CleanCtrConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    # endregion

    # region 高层：步骤编排
    def _execute_steps(self) -> dict[str, Any]:
        """按步骤加载索引、分片并多线程匹配机构名称.

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        total_inserted = 0
        total_skipped = 0
        total_errors = 0

        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            ctr_database_path = self.require_str(self.config.get("institution", "ctr_db_path", fallback=""), "ctr_db_path")
            institution_database_path = self.require_str(cfg.database_path, "database_path")
            cfg.database_path = ctr_database_path  # 主库指向 CTR 数据库
            init_db(cfg)

        with self.step(2, "查询 trials_institution 表并展开 aliases"):
            alias_index = self._load_alias_index(cfg, institution_database_path, ctr_database_path)
            self.logger.info("  alias 去重索引键数: {}", len(alias_index))
            if not alias_index:
                self.logger.warning("  标准机构 aliases 索引为空，未命中记录将写入空字符串")

        with self.step(3, "处理 ctr_trial_institution"):
            inserted, skipped, errors = self._process_table(
                cfg,
                CTRTrialInstitutionRepository,
                alias_index,
                CleanCtrWorker._match_one_entity,
            )
            total_inserted += inserted
            total_skipped += skipped
            total_errors += errors

        with self.step(4, "处理 ctr_trial_investigator"):
            inserted, skipped, errors = self._process_table(
                cfg,
                CTRTrialInvestigatorRepository,
                alias_index,
                CleanCtrWorker._match_one_investigator,
            )
            total_inserted += inserted
            total_skipped += skipped
            total_errors += errors

        with self.step(5, "汇总结果", end_division=False):
            total = total_inserted + total_skipped + total_errors
            self.logger.info(
                "  总计: {} 条, 更新: {}, 跳过: {}, 错误: {}",
                total,
                total_inserted,
                total_skipped,
                total_errors,
            )

        return self.make_result(total, total_inserted, total_skipped, total_errors)

    # endregion

    # region 中层：表处理编排
    def _process_table(
        self,
        cfg: CleanCtrConfig,
        repo_cls: type,
        alias_index: Mapping[str, dict[str, Any]],
        match_fn: _MatchFn,
    ) -> tuple[int, int, int]:
        """按 id 区间多线程处理表.

        Args:
            cfg: 清洗配置。
            repo_cls: Repository 类。
            alias_index: 标准机构 aliases 去重索引。
            match_fn: 单条匹配函数。

        Returns:
            (inserted, skipped, error) 三元组。
        """
        try:
            with get_session_local()() as session:
                repo = repo_cls(session)
                total_rows = repo.count_all()
                if total_rows <= 0:
                    self.logger.info("  {} 表记录总数: {}", repo.model.__tablename__, total_rows)
                    return 0, 0, 0
                id_bounds = repo.get_all_id_bounds()
                if id_bounds is None:
                    self.logger.info("  {} 表记录总数: {}", repo.model.__tablename__, total_rows)
                    return 0, 0, 0
                min_id, max_id = id_bounds
            self.logger.info("  {} 表记录总数: {}", repo_cls.model.__tablename__, total_rows)
            id_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            task_ranges = self._build_task_ranges(cfg, repo_cls, id_ranges)
            if not task_ranges:
                return 0, 0, 0
            results = self._run_thread_fetch(cfg, repo_cls, alias_index, match_fn, task_ranges)
            agg = self.aggregate_thread_results(results)
            return agg["inserted"], agg["skipped"], agg["error"]
        except Exception as exc:
            self.logger.exception("  处理 {} 表失败: {}", repo_cls.model.__tablename__, exc)
            return 0, 0, 1

    # endregion

    # region 中层：数据加载
    def _load_alias_index(
        self,
        cfg: CleanCtrConfig,
        institution_database_path: str,
        database_path: str,
    ) -> dict[str, dict[str, Any]]:
        """从标准机构库加载 trials_institution 并构建 alias 只读索引.

        Args:
            cfg: 清洗配置。
            institution_database_path: 标准机构库数据库路径。
            database_path: 当前数据库路径（用于错误上下文）。

        Returns:
            alias 名称到标准机构信息的去重索引字典。

        Raises:
            DatabaseError: 加载标准机构库失败时抛出。
        """
        institution_cfg = DatabaseConfig(
            database_path=institution_database_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
            create_if_not_exists=cfg.create_if_not_exists,
            db_max_retries=cfg.db_max_retries,
            db_retry_delay=cfg.db_retry_delay,
        )
        try:
            with session_scope(institution_cfg) as session:
                alias_map = TrialInstitutionRepository(session).build_alias_to_clean_name_map()
                alias_index = {k: {"clean_name": v} for k, v in alias_map.items()}
        except Exception as exc:
            raise DatabaseError(
                "加载标准机构 aliases 索引失败",
                context={"database_path": database_path, "institution_database_path": institution_database_path},
                cause=exc,
            ) from exc
        return alias_index

    # endregion

    # region 中层：线程调度
    def _run_thread_fetch(
        self,
        cfg: CleanCtrConfig,
        repo_cls: type,
        alias_index: Mapping[str, dict[str, Any]],
        match_fn: _MatchFn,
        task_ranges: list[tuple[int, int, int]],
    ) -> list[dict[str, int]]:
        """将 id 区间提交到线程池.

        Args:
            cfg: 清洗配置。
            repo_cls: Repository 类。
            alias_index: 标准机构 aliases 去重索引。
            match_fn: 单条匹配函数。
            task_ranges: 任务分片列表。

        Returns:
            各线程统计结果列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end, range_total = rng
            return executor.submit(
                CleanCtrWorker._process_range,
                start,
                end,
                range_total,
                idx,
                cfg,
                repo_cls,
                alias_index,
                match_fn,
                self.logger,
                idx - 1,
                cfg.name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    # endregion

    # region 中层：任务分片构建
    @staticmethod
    def _build_task_ranges(
        cfg: CleanCtrConfig,
        repo_cls: type,
        id_ranges: list[tuple[int, int]],
    ) -> list[tuple[int, int, int]]:
        """为每个 id 区间统计真实记录数，供进度条与线程分片使用.

        Args:
            cfg: 清洗配置。
            repo_cls: Repository 类。
            id_ranges: id 区间列表，每项为 (start_id, end_id)。

        Returns:
            含 (start_id, end_id, range_total) 的任务分片列表。
        """
        task_ranges: list[tuple[int, int, int]] = []
        with session_scope(cfg) as session:
            repo = repo_cls(session)
            for start_id, end_id in id_ranges:
                range_total = repo.count_all_id_range(start_id, end_id)
                if range_total > 0:
                    task_ranges.append((start_id, end_id, range_total))
        return task_ranges

    # endregion

    # region 中层：单线程处理
    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        range_total: int,
        thread_id: int,
        cfg: CleanCtrConfig,
        repo_cls: type,
        alias_index: Mapping[str, dict[str, Any]],
        match_fn: _MatchFn,
        logger: Logger,
        position: int = 0,
        worker_name: str = "CTR试验数据清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """用小事务处理一个 id 区间.

        Args:
            start_id: 区间起始 id（含）。
            end_id: 区间结束 id（含）。
            range_total: 区间内预估记录数，用于进度条。
            thread_id: 线程编号。
            cfg: 清洗配置。
            repo_cls: Repository 类。
            alias_index: 标准机构 aliases 去重索引。
            match_fn: 单条匹配函数。
            logger: 日志记录器。
            position: 进度条位置。
            worker_name: Worker 名称，用于进度条描述。
            pbar_lock: 进度条线程锁。

        Returns:
            含 inserted、skipped、error 计数的统计字典。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats: dict[str, int] = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = create_tqdm(
            total=range_total,
            desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        last_id = start_id - 1
        try:
            while last_id < end_id:
                with session_scope(cfg) as session:
                    repo = repo_cls(session)
                    entities = repo.fetch_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not entities:
                        break
                    for row in entities:
                        last_id = int(getattr(row, "id") or last_id)
                        outcome = match_fn(row, alias_index, logger)
                        stats[outcome] += 1
                        with _lock:
                            pbar.update(1)
                    session.flush()
                if len(entities) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats

    # endregion

    # region 底层：单条匹配
    @staticmethod
    def _match_one_entity(
        row: CTRTrialInstitution,
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
    ) -> _RecordOutcome:
        """匹配单条 ctr_trial_institution ORM 记录并更新 institution_clean_name（不立即 commit）.

        Args:
            row: ChiCTR 参与机构 ORM 记录。
            alias_index: 标准机构 aliases 去重索引。
            logger: 日志记录器。

        Returns:
            匹配结果统计标签。
        """
        record_id = int(getattr(row, "id") or 0)
        name = getattr(row, "institution_name", None)

        try:
            new_clean_name = resolve_clean_name_from_alias(name, alias_index)
            old_clean_name = str(getattr(row, "institution_clean_name") or "")
            if new_clean_name == old_clean_name:
                return "skipped"
            setattr(row, "institution_clean_name", new_clean_name)
            return "inserted"
        except Exception as exc:
            logger.exception(
                "机构名称 aliases 匹配失败: id={}, name={}, error={}",
                record_id,
                name,
                exc,
            )
            return "error"

    @staticmethod
    def _match_one_investigator(
        row: CTRTrialInvestigator,
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
    ) -> _RecordOutcome:
        """匹配单条 ctr_trial_investigator ORM 记录并更新 institution_clean_name（不立即 commit）.

        Args:
            row: ChiCTR 研究者 ORM 记录。
            alias_index: 标准机构 aliases 去重索引。
            logger: 日志记录器。

        Returns:
            匹配结果统计标签。
        """
        record_id = int(getattr(row, "id") or 0)
        name = getattr(row, "institution_name", None)

        try:
            new_clean_name = resolve_clean_name_from_alias(name, alias_index)
            old_clean_name = str(getattr(row, "institution_clean_name") or "")
            if new_clean_name == old_clean_name:
                return "skipped"
            setattr(row, "institution_clean_name", new_clean_name)
            return "inserted"
        except Exception as exc:
            logger.exception(
                "研究者机构名称 aliases 匹配失败: id={}, name={}, error={}",
                record_id,
                name,
                exc,
            )
            return "error"

    # endregion


if __name__ == "__main__":
    CleanCtrWorker.main()

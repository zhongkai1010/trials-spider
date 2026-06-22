"""企业名称 aliases 匹配 run 模块.

对 ``cde_timeline_accept``、``cde_timeline_company`` 两张表按 ``company_name`` 匹配
``trials_company.aliases``：命中则写入标准企业 ``clean_name``，未命中则置 ``company_clean_name`` 为空字符串。

统计口径:
    - inserted: ``company_clean_name`` 发生变更
    - skipped:  计算结果与当前值一致
    - error:    DB 或处理异常
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal, TypeVar

from apps.cde.utils.timeline_clean import resolve_clean_name_from_alias
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import CDETimelineAccept, CDETimelineCompany
from database.repositories.cde_timeline_accept import CDETimelineAcceptRepository
from database.repositories.cde_timeline_company import CDETimelineCompanyRepository
from database.repositories.trials_company import TrialCompanyRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000
_RecordOutcome = Literal["inserted", "skipped", "error"]
_TimelineRepo = TypeVar("_TimelineRepo", CDETimelineAcceptRepository, CDETimelineCompanyRepository)


@dataclass
class TimelineCompanyCleanConfig(DatabaseConfig):
    """[timeline_company_clean] 企业名称 aliases 匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8
    company_database_path: str = ""


class TimelineCompanyCleanWorker(BaseWorker):
    """企业名称 aliases 匹配 Worker：回写 cde 时间线表的 company_clean_name."""

    SECTION: ClassVar[str] = "timeline_company_clean"

    def load_config(self) -> Any:
        """加载 timeline_company_clean 节点配置.

        Returns:
            解析后的 TimelineCompanyCleanConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "timeline_company_clean"
        name = self.config.get(sec, "name", fallback="企业名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_timeline_company_clean.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        company_database_path = self.config.get(sec, "company_database_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  CDE 数据库: {}", db_cfg.database_path)
            self.logger.info("  企业数据库: {}", company_database_path)
        return TimelineCompanyCleanConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            company_database_path=company_database_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        total_inserted = 0
        total_skipped = 0
        total_errors = 0

        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            company_database_path = self.require_str(cfg.company_database_path, "company_database_path")
            init_db(cfg)  # 初始化 CDE 主库连接，供后续时间线表读写

        with self.step(2, "查询 trials_company 表并展开 aliases"):
            alias_index = self._load_alias_index(cfg, company_database_path, database_path)
            self.logger.info("  alias 去重索引键数: {}", len(alias_index))
            if not alias_index:  # 索引为空时仍继续处理，未命中记录统一写空字符串
                self.logger.warning("  标准企业 aliases 索引为空，未命中记录将写入空字符串")

        with self.step(3, "处理 cde_timeline_accept"):
            inserted, skipped, errors = self._process_table(cfg, CDETimelineAcceptRepository, alias_index)
            total_inserted += inserted
            total_skipped += skipped
            total_errors += errors

        with self.step(4, "处理 cde_timeline_company"):
            inserted, skipped, errors = self._process_table(cfg, CDETimelineCompanyRepository, alias_index)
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

    def _load_alias_index(
        self,
        cfg: TimelineCompanyCleanConfig,
        company_database_path: str,
        database_path: str,
    ) -> dict[str, dict[str, Any]]:
        """从企业库加载 trials_company 并构建 alias 只读索引."""
        company_cfg = DatabaseConfig(
            database_path=company_database_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
            create_if_not_exists=cfg.create_if_not_exists,
            db_max_retries=cfg.db_max_retries,
            db_retry_delay=cfg.db_retry_delay,
        )
        try:
            # 企业库与 CDE 库分离，只读加载标准企业 aliases 索引
            with session_scope(company_cfg) as session:
                alias_rows, alias_index = TrialCompanyRepository(session).build_alias_index()
        except Exception as exc:
            raise DatabaseError(
                "加载标准企业 aliases 索引失败",
                context={"database_path": database_path, "company_database_path": company_database_path},
                cause=exc,
            ) from exc
        self.logger.info("  标准企业 aliases 展开条数: {}", len(alias_rows))
        return alias_index

    def _process_table(
        self,
        cfg: TimelineCompanyCleanConfig,
        repo_cls: type[_TimelineRepo],
        alias_index: Mapping[str, dict[str, Any]],
    ) -> tuple[int, int, int]:
        """按 id 区间多线程处理单张时间线表."""
        try:
            with get_session_local()() as session:
                repo = repo_cls(session)
                total_rows = repo.count_all()
                if total_rows <= 0:  # 空表直接跳过，避免无意义的多线程调度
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
            if not task_ranges:  # id 区间存在但无真实记录时跳过
                return 0, 0, 0
            results = self._run_thread_fetch(cfg, repo_cls, alias_index, task_ranges)
            agg = self.aggregate_thread_results(results)
            return agg["inserted"], agg["skipped"], agg["error"]
        except Exception as exc:
            self.logger.exception("  处理 {} 表失败: {}", repo_cls.model.__tablename__, exc)
            return 0, 0, 1

    @staticmethod
    def _build_task_ranges(
        cfg: TimelineCompanyCleanConfig,
        repo_cls: type[_TimelineRepo],
        id_ranges: list[tuple[int, int]],
    ) -> list[tuple[int, int, int]]:
        """为每个 id 区间统计真实记录数，供进度条与线程分片使用."""
        task_ranges: list[tuple[int, int, int]] = []
        with session_scope(cfg) as session:
            repo = repo_cls(session)
            for start_id, end_id in id_ranges:
                # 进度条总量使用真实记录数，避免 id 空洞导致进度失真
                range_total = repo.count_all_id_range(start_id, end_id)
                if range_total > 0:
                    task_ranges.append((start_id, end_id, range_total))
        return task_ranges

    def _run_thread_fetch(
        self,
        cfg: TimelineCompanyCleanConfig,
        repo_cls: type[_TimelineRepo],
        alias_index: Mapping[str, dict[str, Any]],
        task_ranges: list[tuple[int, int, int]],
    ) -> list[dict[str, int]]:
        """将 id 区间提交到线程池."""
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end, range_total = rng
            # 每个线程独立处理一段 id 范围，降低写锁竞争
            return executor.submit(
                TimelineCompanyCleanWorker._process_range,
                start,
                end,
                range_total,
                idx,
                cfg,
                repo_cls,
                alias_index,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _match_one_entity(
        row: CDETimelineAccept | CDETimelineCompany,
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
    ) -> _RecordOutcome:
        """匹配单条 ORM 记录并更新 company_clean_name（不立即 commit）."""
        record_id = int(getattr(row, "id") or 0)
        company_name = getattr(row, "company_name", None)

        try:
            new_clean_name = resolve_clean_name_from_alias(company_name, alias_index)
            old_clean_name = str(getattr(row, "company_clean_name") or "")
            if new_clean_name == old_clean_name:  # 值未变化不计入更新
                return "skipped"
            setattr(row, "company_clean_name", new_clean_name)
            return "inserted"
        except Exception as exc:
            logger.exception(
                "企业名称 aliases 匹配失败: id={}, company_name={}, error={}",
                record_id,
                company_name,
                exc,
            )
            return "error"

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        range_total: int,
        thread_id: int,
        cfg: TimelineCompanyCleanConfig,
        repo_cls: type[_TimelineRepo],
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "企业名称清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """用小事务处理一个 id 区间."""
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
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
                    # keyset 分页读取当前 id 窗口，避免 OFFSET 深分页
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
                        outcome = TimelineCompanyCleanWorker._match_one_entity(row, alias_index, logger)
                        stats[outcome] += 1
                        with _lock:
                            pbar.update(1)
                    session.flush()  # 批次写入后 flush，由 session_scope 统一 commit
                if len(entities) < _BATCH_SIZE:  # 当前窗口已读完
                    break
        except Exception as exc:
            logger.exception("子线程处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    TimelineCompanyCleanWorker.main()

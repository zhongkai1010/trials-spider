"""同步研究者表中的机构标准化字段.

对 ``trials_investigator_project`` 表按 ``institution_name`` 匹配
``trials_institution.aliases``：命中则回填 ``institution_clean_name`` 及省市区地址字段，未命中跳过。

统计口径:
    - inserted: 命中并回填了字段
    - skipped:  人工记录、空名称或无匹配
    - error:    DB 或处理异常
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.institution.trials_institution import TrialInstitutionRepository
from database.repositories.investigator.trials_investigator_project import TrialsInvestigatorProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000


@dataclass
class InstitutionNameConfig(DatabaseConfig):
    """[institution_name] 任务配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    institution_database_path: str = ""


class InstitutionNameWorker(BaseWorker):
    """根据机构名称库回填研究者机构清洗字段."""

    SECTION: ClassVar[str] = "institution_name"

    # region 顶层：配置加载
    def load_config(self) -> InstitutionNameConfig:
        """加载 [institution_name] 配置.

        Returns:
            解析后的 InstitutionNameConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="研究者机构名称同步")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.institution_name.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        institution_database_path = self.config.get(self.section, "database_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", max(1, thread_count))
            self.logger.info("  主数据库: {}", db_cfg.database_path)
            self.logger.info("  机构数据库: {}", institution_database_path)
        return InstitutionNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            institution_database_path=institution_database_path,
        )

    # endregion

    # region 高层：步骤编排
    def _execute_steps(self) -> dict[str, Any]:
        """按步骤加载索引、分片并多线程同步机构字段."""
        with self.step(1, "加载配置并初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            self.require_str(cfg.institution_database_path, "institution_database_path")
            init_db(cfg)

        with self.step(2, "查询 trials_institution 表并展开 aliases"):
            alias_index = self._load_alias_index(cfg)
            self.logger.info("  alias 去重索引键数: {}", len(alias_index))
            if not alias_index:
                self.logger.warning("  标准机构 aliases 索引为空，所有记录将跳过")

        with self.step(3, "统计研究者名称记录并拆分 id 范围"):
            try:
                with get_session_local()() as session:
                    repo = TrialsInvestigatorProjectRepository(session)
                    names_total = repo.count_all_names()
                    id_bounds = repo.get_all_id_bounds()
            except Exception as exc:
                raise DatabaseError(
                    "统计研究者名称记录失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  待处理记录数: {}", names_total)
            if names_total <= 0 or id_bounds is None:
                return self.empty_result(ok=True)
            min_id, max_id = id_bounds
            # 按 id 范围拆分任务，避免 OFFSET 深分页在大表上持续变慢。
            id_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            # 为每个 id 区间补充真实记录数，避免进度条把 id 空洞也算入总量。
            task_ranges = self._build_task_ranges(cfg, id_ranges)
            self.logger.info("  任务数: {}", len(task_ranges))

        with self.step(4, "同步机构字段"):
            results = self._run_thread_fetch(cfg, alias_index, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    # endregion

    # region 中层：数据加载
    def _load_alias_index(
        self,
        cfg: InstitutionNameConfig,
    ) -> dict[str, dict[str, Any]]:
        """从机构库加载 trials_institution 并构建 alias 匹配索引.

        Args:
            cfg: 配置。

        Returns:
            alias 名称到机构标准字段的索引字典，字段含 clean_name/province/city/district/address。

        Raises:
            DatabaseError: 加载机构库失败时抛出。
        """
        institution_cfg = DatabaseConfig(
            database_path=cfg.institution_database_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
            create_if_not_exists=cfg.create_if_not_exists,
            db_max_retries=cfg.db_max_retries,
            db_retry_delay=cfg.db_retry_delay,
        )
        try:
            with session_scope(institution_cfg) as session:
                alias_index = TrialInstitutionRepository(session).build_match_index()
        except Exception as exc:
            raise DatabaseError(
                "加载标准机构 aliases 索引失败",
                context={"institution_database_path": cfg.institution_database_path},
                cause=exc,
            ) from exc
        return alias_index

    # endregion

    # region 中层：线程调度
    def _run_thread_fetch(
        self,
        cfg: InstitutionNameConfig,
        alias_index: Mapping[str, dict[str, Any]],
        task_ranges: list[tuple[int, int, int]],
    ) -> list[dict[str, int]]:
        """将 id 范围提交到线程池.

        Args:
            cfg: 配置。
            alias_index: 机构 aliases 匹配索引。
            task_ranges: 任务分片列表。

        Returns:
            各线程统计结果列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start_id, end_id, range_total = rng
            return executor.submit(
                InstitutionNameWorker._process_range,
                start_id,
                end_id,
                range_total,
                idx,
                cfg,
                alias_index,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    # endregion

    # region 中层：任务分片构建
    @staticmethod
    def _build_task_ranges(
        cfg: InstitutionNameConfig,
        id_ranges: list[tuple[int, int]],
    ) -> list[tuple[int, int, int]]:
        """为每个 id 区间统计真实记录数.

        Args:
            cfg: 配置。
            id_ranges: id 区间列表。

        Returns:
            含 (start_id, end_id, range_total) 的任务分片列表。
        """
        task_ranges: list[tuple[int, int, int]] = []
        with session_scope(cfg) as session:
            repo = TrialsInvestigatorProjectRepository(session)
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
        cfg: InstitutionNameConfig,
        alias_index: Mapping[str, dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "研究者机构名称同步",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """用小事务处理一个 id 区间.

        Args:
            start_id: 区间起始 id（含）。
            end_id: 区间结束 id（含）。
            range_total: 区间内预估记录数，用于进度条。
            thread_id: 线程编号。
            cfg: 配置。
            alias_index: 机构 aliases 匹配索引。
            logger: 日志记录器。
            position: 进度条位置。
            worker_name: Worker 名称。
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
                    repo = TrialsInvestigatorProjectRepository(session)
                    rows = repo.fetch_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not rows:
                        break
                    for row in rows:
                        last_id = int(getattr(row, "id") or last_id)
                        try:
                            # 人工记录不覆盖，避免自动同步覆盖人工修正结果。
                            if int(getattr(row, "is_manual") or 0) == 1:
                                stats["skipped"] += 1
                                continue
                            inst = str(getattr(row, "institution_name") or "").strip()
                            if not inst:
                                stats["skipped"] += 1
                                continue
                            # 从预加载的 aliases 索引中查找机构标准字段。
                            info = alias_index.get(inst)
                            if not info:
                                stats["skipped"] += 1
                                continue
                            setattr(row, "institution_clean_name", info.get("clean_name"))
                            setattr(row, "country", None)
                            setattr(row, "province", info.get("province"))
                            setattr(row, "city", info.get("city"))
                            setattr(row, "district", info.get("district"))
                            setattr(row, "address", info.get("address"))
                            stats["inserted"] += 1
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception("机构字段同步失败: id={}, error={}", getattr(row, "id", None), exc)
                        finally:
                            pbar.update(1)
                    session.flush()
                if len(rows) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("机构字段区间处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            pbar.close()
        return stats

    # endregion


if __name__ == "__main__":
    InstitutionNameWorker.main()

"""同步研究者表中的机构标准化字段。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution_project import TrialsInstitutionProjectRepository
from database.repositories.trials_investigator_project import TrialsInvestigatorProjectRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000


@dataclass
class InstitutionNameConfig(DatabaseConfig):
    """[institution_name] 任务配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    institution_database_path: str = ""


class InstitutionNameWorker(BaseWorker):
    """根据机构名称库回填研究者机构清洗字段。"""

    SECTION: ClassVar[str] = "institution_name"

    def load_config(self) -> Any:
        """加载 [institution_name] 配置。"""
        db_cfg = load_database_config(self.config, self.logger)
        sec = "institution_name"
        name = self.config.get(sec, "name", fallback="研究者机构名称同步")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.institution_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        institution_database_path = self.config.get(sec, "database_path", fallback="")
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

    def _execute_steps(self) -> dict[str, Any]:
        """按 id 窗口批量同步机构标准化字段。"""
        with self.step(1, "加载配置并初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            self.require_str(cfg.institution_database_path, "institution_database_path")

        with self.step(2, "统计研究者名称记录"):
            try:
                # 初始化主库连接后统计总量和 id 边界，后续按 id 窗口稳定分页。
                init_db(cfg)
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

        with self.step(3, "拆分 id 范围"):
            min_id, max_id = id_bounds
            # 按 id 范围拆分任务，避免 OFFSET 深分页在大表上持续变慢。
            id_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
            # 为每个 id 区间补充真实记录数，避免进度条把 id 空洞也算入总量。
            task_ranges = self._build_task_ranges(cfg, id_ranges)
            self.logger.info("  任务数: {}", len(task_ranges))

        with self.step(4, "同步机构字段"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: InstitutionNameConfig,
        task_ranges: list[tuple[int, int, int]],
    ) -> list[dict[str, int]]:
        """将 id 范围提交到线程池。"""

        def _submit(executor, idx, rng):
            start_id, end_id, range_total = rng
            # 每个线程处理独立 id 区间，降低主库写入事务的互相等待。
            return executor.submit(
                InstitutionNameWorker._process_range,
                start_id,
                end_id,
                range_total,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _build_task_ranges(
        cfg: InstitutionNameConfig,
        id_ranges: list[tuple[int, int]],
    ) -> list[tuple[int, int, int]]:
        """为每个 id 区间统计真实记录数。"""
        task_ranges: list[tuple[int, int, int]] = []
        with session_scope(cfg) as session:
            repo = TrialsInvestigatorProjectRepository(session)
            for start_id, end_id in id_ranges:
                # 进度条总量使用真实记录数，不直接使用可能存在空洞的 id 跨度。
                range_total = repo.count_all_id_range(start_id, end_id)
                if range_total > 0:
                    task_ranges.append((start_id, end_id, range_total))
        return task_ranges

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        range_total: int,
        thread_id: int,
        cfg: InstitutionNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "研究者机构名称同步",
    ) -> dict[str, int]:
        """用小事务处理一个 id 区间。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        pbar = create_tqdm(
            total=range_total,
            desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        # 机构库只读、研究者库读写分离为两个会话，避免跨库事务互相影响。
        inst_cfg = DatabaseConfig(
            database_path=cfg.institution_database_path,
            use_wal_mode=cfg.use_wal_mode,
            busy_timeout_ms=cfg.busy_timeout_ms,
        )
        last_id = start_id - 1
        try:
            while last_id < end_id:
                # 按 last_id 递进读取窗口，避免 OFFSET 深分页并保证不会重复读取。
                with session_scope(cfg) as session:
                    names_repo = TrialsInvestigatorProjectRepository(session)
                    rows = names_repo.fetch_entities_id_window(
                        min_id=start_id,
                        max_id=end_id,
                        after_id=last_id,
                        limit=_BATCH_SIZE,
                    )
                    if not rows:
                        break
                    with session_scope(inst_cfg) as inst_session:
                        inst_repo = TrialsInstitutionProjectRepository(inst_session)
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
                                info = inst_repo.find_payload_by_name(name=inst)
                                if not info:
                                    stats["skipped"] += 1
                                    continue
                                # 命中机构标准库后回填清洗名称和行政区划字段。
                                setattr(row, "institution_clean_name", info.get("institution_clean_name"))
                                setattr(row, "country", info.get("country"))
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
                # 如果当前区间没有更多记录，则退出循环
                if len(rows) < _BATCH_SIZE:
                    break
        except Exception as exc:
            logger.exception("机构字段区间处理失败: start_id={} end_id={}, error={}", start_id, end_id, exc)
            stats["error"] += 1
        finally:
            pbar.close()
        return stats


if __name__ == "__main__":
    InstitutionNameWorker.main()

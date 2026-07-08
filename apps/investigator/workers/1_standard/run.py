"""标准研究者信息基础数据 run 模块."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.investigator.utils.standard_institutions import find_sync_payload_for_institution_name
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cfdi.cfdi_investigator import CFDIInvestigatorRepository
from database.repositories.institution.trials_institution import TrialInstitutionRepository
from database.repositories.investigator.trials_investigator import TrialInvestigatorRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class StandardConfig(DatabaseConfig):
    """[standard] 标准研究者信息基础数据配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 10
    cfdi_db_path: str = ""
    institution_database_path: str = ""


class StandardWorker(BaseWorker):
    """标准研究者信息基础数据 Worker。"""

    SECTION: ClassVar[str] = "standard"

    _write_lock: ClassVar[threading.Lock | None] = None

    @classmethod
    def _get_write_lock(cls) -> threading.Lock:
        """获取 SQLite 写入互斥锁，确保多线程同一时刻只有一人在写。"""
        if cls._write_lock is None:
            cls._write_lock = threading.Lock()
        return cls._write_lock

    def load_config(self) -> Any:
        """加载 standard 节点配置。

        Returns:
            解析后的 StandardConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="标准研究者信息基础数据")
        log_filename = self.config.get(self.section, "log_filename", fallback="investigator.standard.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=10)
        cfdi_db_path = self.config.get("investigator", "cfdi_db_path", fallback="")
        institution_database_path = self.config.get(self.section, "database_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  CFDI数据库路径: {}", cfdi_db_path)
            self.logger.info("  机构库路径: {}", institution_database_path)
        return StandardConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            cfdi_db_path=cfdi_db_path,
            institution_database_path=institution_database_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤加载机构基准、分片并多线程写入标准研究者表。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")
            cfdi_db_path = self.require_str(cfg.cfdi_db_path, "cfdi_db_path")
        # endregion

        # region 步骤2: 查询标准机构基础数据
        with self.step(2, "查询 trials_institution 基础数据"):
            try:
                inst_cfg = DatabaseConfig(
                    database_path=cfg.institution_database_path,
                    use_wal_mode=cfg.use_wal_mode,
                    busy_timeout_ms=cfg.busy_timeout_ms,
                )
                with session_scope(inst_cfg) as session:
                    base_rows = TrialInstitutionRepository(session).fetch_all()
            except Exception as exc:
                raise DatabaseError(
                    "查询标准机构基础数据失败",
                    context={"institution_database_path": cfg.institution_database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  基础数据行数: {}", len(base_rows))
        # endregion

        # region 步骤3: 统计 CFDI 研究者分组总数
        with self.step(3, "从配置获取 cfdi_db_path 并查询待处理总数"):
            try:
                with session_scope(DatabaseConfig(database_path=cfdi_db_path)) as session:
                    cfdi_repo = CFDIInvestigatorRepository(session)
                    sample_rows = cfdi_repo.fetch_group_sample(limit=5)
                    total_groups = cfdi_repo.count_groups()
            except Exception as exc:
                raise DatabaseError(
                    "查询 CFDI 研究者分组总数失败",
                    context={"cfdi_db_path": cfdi_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需处理分组数: {}", total_groups)
            self.logger.info("  查询样例条数: {}", len(sample_rows or []))
            if total_groups <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤4: 按线程数划分索引区间
        with self.step(4, "根据线程数划分任务范围"):
            task_ranges = self.split_task_ranges(total_groups, cfg.thread_count)
            self.logger.info("  切片数量: {}", len(task_ranges))
        # endregion

        # region 步骤5: 多线程按区间处理并 upsert
        with self.step(5, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, base_rows, task_ranges)
        # endregion

        # region 步骤6: 汇总各线程统计
        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: StandardConfig,
        standard_institution_rows: list[dict[str, Any]],
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各 CFDI 分组区间的处理任务。

        Args:
            cfg: 含 cfdi_db_path、database_path 等的配置。
            standard_institution_rows: 标准机构全表数据。
            task_ranges: 各线程负责的 (start_idx, end_idx) 闭区间列表。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个 CFDI 分组区间的处理任务。"""
            start, end = rng
            return executor.submit(
                StandardWorker._process_range,
                start,
                end,
                idx,
                cfg,
                standard_institution_rows,
                self.logger,
                idx - 1,
                self.worker_name,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: StandardConfig,
        standard_institution_rows: list[dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "标准研究者",
    ) -> dict[str, int]:
        """处理指定偏移闭区间 [start_idx, end_idx] 的 CFDI 研究者分组。

        Args:
            start_idx: 区间起始下标（含）。
            end_idx: 区间结束下标（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 cfdi_db_path、database_path 的配置。
            standard_institution_rows: 标准机构全表数据。
            logger: 用于记录单条写入失败的日志器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = end_idx - start_idx + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=limit,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
        )
        # endregion
        try:
            # region 2. 从 CFDI 库按区间拉取分组记录
            with session_scope(DatabaseConfig(database_path=cfg.cfdi_db_path, use_wal_mode=cfg.use_wal_mode, busy_timeout_ms=cfg.busy_timeout_ms)) as read_session:
                rows = CFDIInvestigatorRepository(read_session).fetch_groups_range(start_idx, limit)
            # endregion

            # region 3. 在写锁保护下匹配标准机构并 upsert 标准研究者表
            write_lock = StandardWorker._get_write_lock()
            with write_lock:
                with session_scope(cfg) as write_session:
                    investigators_repo = TrialInvestigatorRepository(write_session)
                    for row in rows or []:
                        institution_name = str(row.get("institution_name") or "").strip()
                        principal_investigator = str(row.get("principal_investigator") or "").strip()
                        if not institution_name or not principal_investigator:
                            # 空机构名或研究者名跳过
                            stats["skipped"] += 1
                            pbar.update(1)
                            continue

                        raw_specialty = str(row.get("specialty_names") or "").strip()
                        specialty_values = [s.strip() for s in raw_specialty.split(",") if s and s.strip()]
                        specialty_json = json.dumps(sorted(set(specialty_values)), ensure_ascii=False)
                        specialty_name = specialty_json if specialty_values else None
                        registration_time = str(row.get("registration_time") or "").strip() or None
                        sync_payload = find_sync_payload_for_institution_name(
                            standard_institution_rows,
                            institution_name,
                        )
                        canonical_institution_name = sync_payload.get("institution_clean_name") or "".strip() if sync_payload else institution_name
                        country = sync_payload.get("country") if sync_payload else None
                        province = sync_payload.get("province") if sync_payload else None
                        city = sync_payload.get("city") if sync_payload else None
                        district = sync_payload.get("district") if sync_payload else None
                        address = sync_payload.get("address") if sync_payload else None

                        try:
                            # 单条写入使用 savepoint 隔离，锁内整体提交以保证原子性
                            with write_session.begin_nested():
                                result = investigators_repo.upsert_record(
                                    name=principal_investigator,
                                    clean_name=principal_investigator,
                                    institution_name=canonical_institution_name,
                                    institution_clean_name=canonical_institution_name,
                                    specialty_name=specialty_name,
                                    country=country,
                                    province=province,
                                    city=city,
                                    district=district,
                                    address=address,
                                    source="cfdi",
                                    registration_time=registration_time,
                                    is_manual=0,
                                    commit=False,
                                )
                            if result in ("inserted", "updated"):
                                stats["inserted"] += 1
                            else:
                                stats["skipped"] += 1
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception(
                                "  写入失败: principal_investigator={}, institution_name={}, err={}",
                                principal_investigator,
                                institution_name,
                                exc,
                            )
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.exception("标准研究者子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            # region 4. 关闭进度条
            pbar.refresh()
            pbar.close()
            # endregion
        return stats


if __name__ == "__main__":
    StandardWorker.main()

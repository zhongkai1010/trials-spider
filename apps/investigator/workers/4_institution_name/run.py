"""机构名称规范化 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db, session_scope
from databse.repositories.trials_institution_names import TrialsInstitutionNamesRepository
from databse.repositories.trials_investigator_names import TrialsInvestigatorNamesRepository


@dataclass
class InstitutionNameConfig(DatabaseConfig):
    """[institution_name] 机构名称规范化配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class InstitutionNameWorker(BaseWorker):
    """机构名称规范化 Worker。"""

    SECTION: ClassVar[str] = "institution_name"

    def load_config(self) -> Any:
        """加载 institution_name 节点配置。

        Returns:
            解析后的 InstitutionNameConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "institution_name"
        name = self.config.get(sec, "name", fallback="机构名称规范化")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.institution_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  并发线程数: %d", max(1, thread_count))
            self.logger.info("  主库路径: %s", db_cfg.database_path)
        return InstitutionNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def execute(self) -> Dict[str, Any]:
        """执行机构名称规范化全流程。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤统计、分片并多线程同步 trials_investigator_names 机构字段。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计待处理记录总数
        with self.step(2, "统计 trials_investigator_names 总数"):
            try:
                init_db(db_path=database_path)
                with get_session_local()() as session:
                    names_total = TrialsInvestigatorNamesRepository(session).count_all_names()
            except Exception as exc:
                raise DatabaseError(
                    "统计研究者名称记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需处理记录数: %d", names_total)
            if names_total <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 按线程数划分索引区间
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(names_total, cfg.thread_count)
            self.logger.info("  切片数量: %d", len(task_ranges))
        # endregion

        # region 步骤4: 多线程按区间同步机构规范化字段
        with self.step(4, "多线程按任务范围处理 trials_investigator_names"):
            results = self._run_thread_fetch(cfg, task_ranges)
        # endregion

        # region 步骤5: 汇总各线程统计
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: InstitutionNameConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各研究者名称区间的机构同步任务。

        Args:
            cfg: 含 database_path、thread_count 等的配置。
            task_ranges: 各线程负责的 (start_idx, end_idx) 闭区间列表。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个研究者名称区间的处理任务。"""
            start, end = rng
            return executor.submit(
                InstitutionNameWorker._process_range,
                start,
                end,
                idx,
                cfg,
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
        cfg: InstitutionNameConfig,
        logger: logging.Logger,
        position: int = 0,
        worker_name: str = "机构名称规范化",
    ) -> Dict[str, int]:
        """处理 trials_investigator_names 指定 id 区间并同步机构规范化字段。

        Args:
            start_idx: 任务区间内最小行下标（含）。
            end_idx: 任务区间内最大行下标（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 用于记录区间执行异常的日志器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。

        Returns:
            本区间 inserted（原 updated）、skipped、error 计数。
        """
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        limit = max(0, end_idx - start_idx + 1)
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=limit,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
        )
        # endregion
        try:
            with session_scope(cfg.database_path) as session:
                names_repo = TrialsInvestigatorNamesRepository(session)
                inst_repo = TrialsInstitutionNamesRepository(session)
                # region 2. 按区间拉取研究者名称记录
                rows = names_repo.fetch_range(offset=start_idx, limit=limit)
                # endregion

                # region 3. 匹配机构名称并写回规范化字段
                for row in rows or []:
                    pbar.update(1)
                    raw_id = row.get("id")
                    if raw_id is None:
                        # 无 id 跳过
                        stats["skipped"] += 1
                        continue
                    try:
                        row_id = int(raw_id)
                    except (TypeError, ValueError):
                        stats["error"] += 1
                        continue
                    if int(row.get("is_manual") or 0) == 1:
                        # 手工记录跳过
                        stats["skipped"] += 1
                        continue
                    inst = str(row.get("institution_name") or "").strip()
                    if not inst:
                        # 空机构名跳过
                        stats["skipped"] += 1
                        continue
                    info = inst_repo.find_payload_by_name(name=inst)
                    if not info:
                        # 匹配失败跳过
                        stats["skipped"] += 1
                        continue
                    # 写回机构规范化字段
                    ok = names_repo.update_institution_by_id(
                        row_id=row_id,
                        institution_clean_name=info.get("institution_clean_name"),
                        country=info.get("country"),
                        province=info.get("province"),
                        city=info.get("city"),
                        district=info.get("district"),
                        address=info.get("address"),
                    )
                    if ok:
                        stats["inserted"] += 1
                    else:
                        stats["skipped"] += 1
                # endregion
        except Exception:
            logger.error(
                "task_institution 区间[%d-%d] 执行异常",
                start_idx,
                end_idx,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            # region 4. 关闭进度条
            pbar.refresh()
            pbar.close()
            # endregion
        return stats

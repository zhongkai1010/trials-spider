"""CFDI 监督检查数据同步 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取待解析记录
步骤3: 划分任务范围
步骤4: 多线程同步监督检查数据
步骤5: 汇总结果
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.cfdi_inspections import CFDIInspectionsRepository


@dataclass
class InspectionConfig(DatabaseConfig):
    """[inspection] 监督检查数据同步配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 3


class InspectionWorker(BaseWorker):
    """监督检查数据同步 Worker：从机构 JSON 同步到 cfdi_inspections。"""

    SECTION: ClassVar[str] = "inspection"

    def load_config(self) -> Any:
        """加载 inspection 节点配置。

        Returns:
            解析后的 ``InspectionConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "inspection"
        name = self.config.get(sec, "name", fallback="监督检查数据同步")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_inspection.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=3))
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  线程数: %d", thread_count)
        return InspectionConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行监督检查数据同步全流程。

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行监督检查数据同步。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        with self.step(2, "读取待解析记录"):
            rows = self._load_pending_rows(cfg)
            total_count = len(rows)
            if total_count == 0:
                self.logger.info("  没有需要处理的监督检查数据")
            else:
                self.logger.info("  监督检查数据记录读取完成，总数 = %d", total_count)

        if total_count == 0:
            return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程同步监督检查数据"):
            results = self._run_thread_fetch(cfg, task_ranges, rows)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  同步成功: %d", agg["inserted"])
            self.logger.info("  同步失败: %d", agg["error"])

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _load_pending_rows(self, cfg: InspectionConfig) -> List[Tuple[str, str, str]]:
        """读取含监督检查 JSON 的机构记录。

        Args:
            cfg: 含 database_path 的配置。

        Returns:
            (registration_number, institution_name, json_data) 元组列表。
        """
        try:
            with session_scope(cfg.database_path) as session:
                return CFDIInspectionsRepository(session).list_institutions_with_inspections()
        except Exception as exc:
            raise DatabaseError(
                "读取监督检查数据失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _run_thread_fetch(
        self,
        cfg: InspectionConfig,
        task_ranges: List[Tuple[int, int]],
        rows: List[Tuple[str, str, str]],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各索引区间的同步任务。"""

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                InspectionWorker._process_range,
                start,
                end,
                idx,
                cfg,
                rows,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: InspectionConfig,
        rows: List[Tuple[str, str, str]],
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """处理指定索引闭区间内的监督检查同步记录。"""
        success_count = 0
        error_count = 0
        slice_rows = rows[start_index : end_index + 1]
        pbar = create_tqdm(
            total=len(slice_rows),
            desc=f"线程{thread_id}",
            unit="条",
            ncols=120,
            position=thread_id - 1,
            leave=True,
        )
        try:
            with session_scope(cfg.database_path) as session:
                repo = CFDIInspectionsRepository(session)
                for registration_number, institution_name, json_data in slice_rows:
                    institution_name = (institution_name or "").strip()
                    try:
                        repo.sync_from_json(registration_number, institution_name, json_data)
                        logger.debug(
                            "  监督检查数据同步成功: registration_number=%s",
                            registration_number,
                        )
                        success_count += 1
                    except Exception as exc:
                        error_count += 1
                        logger.error(
                            "  监督检查数据同步失败: registration_number=%s, error=%s",
                            registration_number,
                            exc,
                            exc_info=True,
                        )
                    pbar.update(1)
        finally:
            pbar.close()
        return {"inserted": success_count, "skipped": 0, "error": error_count}

"""CFDI 研究者数据同步 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取待解析记录
步骤3: 划分任务范围
步骤4: 多线程同步研究者数据
步骤5: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.cfdi.utils.institution_extract import count_investigator_json_stats
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cfdi_investigator import CFDIInvestigatorRepository
from database.repositories.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class InvestigatorConfig(DatabaseConfig):
    """[investigator] 研究者数据同步配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 3


class InvestigatorWorker(BaseWorker):
    """研究者数据同步 Worker：从机构 JSON 同步到 cfdi_investigator。"""

    SECTION: ClassVar[str] = "investigator"

    def load_config(self) -> Any:
        """加载 investigator 节点配置。

        Returns:
            解析后的 ``InvestigatorConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="研究者数据同步")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_investigator.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(self.section, "thread_count", fallback=3))
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  线程数: {}", thread_count)
        return InvestigatorConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行研究者数据同步。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()

        with self.step(2, "读取待解析记录"):
            rows = self._load_pending_rows(cfg)
            total_count = len(rows)
            if total_count == 0:
                self.logger.info("  没有需要处理的研究者数据")
            else:
                self.logger.info("  研究者数据记录读取完成，总数 = {}", total_count)

        if total_count == 0:
            return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程同步研究者数据"):
            results = self._run_thread_fetch(cfg, task_ranges, rows)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  同步成功: {}", agg["inserted"])
            self.logger.info("  同步失败: {}", agg["error"])

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _load_pending_rows(self, cfg: InvestigatorConfig) -> list[tuple[str, str, str]]:
        """读取含研究者 JSON 的机构记录。

        Args:
            cfg: 含 database_path 的配置。

        Returns:
            (registration_number, institution_name, json_data) 元组列表。
        """
        try:
            with session_scope(cfg) as session:
                return CFDIInvestigatorRepository(session).list_institutions_with_investigators()
        except Exception as exc:
            raise DatabaseError(
                "读取研究者数据失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _run_thread_fetch(
        self,
        cfg: InvestigatorConfig,
        task_ranges: list[tuple[int, int]],
        rows: list[tuple[str, str, str]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的同步任务。"""

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                InvestigatorWorker._process_range,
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
        cfg: InvestigatorConfig,
        rows: list[tuple[str, str, str]],
        logger: Logger,
    ) -> dict[str, int]:
        """处理指定索引闭区间内的研究者同步记录。"""
        success_count = 0
        error_count = 0
        slice_rows = rows[start_index : end_index + 1]
        pbar = create_tqdm(
            total=len(slice_rows),
            desc=f"线程{thread_id}",
            unit="条",
            ncols=120,
            position=thread_id - 1,
            leave=False,
        )
        try:
            with session_scope(cfg) as session:
                investigator_repo = CFDIInvestigatorRepository(session)
                institution_repo = CFDIInstitutionRepository(session)
                for registration_number, institution_name, json_data in slice_rows:
                    institution_name = (institution_name or "").strip()
                    try:
                        investigator_repo.sync_from_json(
                            registration_number,
                            institution_name,
                            json_data,
                        )
                        specialty_count, investigator_count = count_investigator_json_stats(
                            json_data
                        )
                        institution_repo.update_institution_extract_counts(
                            registration_number,
                            specialty_count=specialty_count,
                            investigator_count=investigator_count,
                        )
                        logger.debug(
                            "  研究者数据同步成功: registration_number={}",
                            registration_number,
                        )
                        success_count += 1
                    except Exception as exc:
                        error_count += 1
                        logger.exception("  研究者数据同步失败: registration_number={}, error={}", registration_number, exc)
                    pbar.update(1)
        finally:
            pbar.close()
        return {"inserted": success_count, "skipped": 0, "error": error_count}


if __name__ == "__main__":
    InvestigatorWorker.main()

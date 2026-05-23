"""ChiCTR 目标疾病信息解析 run 模块."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.config import DatabaseConfig, load_database_config
from common.exceptions import STEP_ABORT_EXCEPTIONS, DatabaseError
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.ctr_trials_details import CTRTrialsDetailsRepository
from databse.repositories.ctr_trials_diseases import CTRTrialsDiseasesRepository


@dataclass
class DiseaseConfig(DatabaseConfig):
    """[disease] 目标疾病解析配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1


class DiseaseWorker(BaseWorker):
    """ChiCTR 目标疾病解析 Worker：从详情表拆解目标疾病数据写入子表。"""

    SECTION: ClassVar[str] = "disease"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "disease"
        name = self.config.get(sec, "name", fallback="目标疾病解析")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_disease.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count = cpu_count() or 1
            tc_label = f"自动 = {thread_count}"
        else:
            thread_count = max(1, int(raw_tc))
            tc_label = str(thread_count)

        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  线程数: %s", tc_label)

        return DiseaseConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.logger.info("  数据库路径: %s", cfg.database_path)

        with self.step(2, "查询已解析详情总数"):
            try:
                init_db(db_path=cfg.database_path)
                with get_session_local()() as session:
                    total_count = CTRTrialsDetailsRepository(session).count_parsed()
            except Exception as exc:
                raise DatabaseError("查询已解析详情总数失败", cause=exc) from exc

            self.logger.info("  is_parsed=1 总条数: %d", total_count)
            if total_count <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程写入目标疾病表"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["skipped"] + agg["error"]
            self.logger.info(
                "  成功=%d，跳过=%d，失败=%d",
                agg["inserted"],
                agg["skipped"],
                agg["error"],
            )
            if agg["error"] > 0 and agg["inserted"] == 0:
                self.logger.warning(
                    "  全部失败时请查看步骤4中各线程的首条 ERROR（逐条失败默认不再打完整堆栈）"
                )

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: DiseaseConfig,
        task_ranges: List[Tuple[int, int]],
    ) -> List[Dict[str, int]]:
        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                DiseaseWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: DiseaseConfig,
        logger: logging.Logger,
    ) -> Dict[str, int]:
        inserted = 0
        skipped = 0
        error = 0
        if start_index > end_index:
            return {"inserted": 0, "skipped": 0, "error": 0}

        limit = end_index - start_index + 1
        offset = start_index

        try:
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                rows = CTRTrialsDetailsRepository(session).fetch_parsed_disease_range(limit, offset)
        except Exception as exc:
            logger.error(
                "  线程 %d 查询 ctr_trials_details 失败（offset=%d, limit=%d）: %s",
                thread_id,
                offset,
                limit,
                exc,
                exc_info=True,
            )
            return {"inserted": 0, "skipped": 0, "error": limit}

        pbar = create_tqdm(
            total=len(rows),
            desc=f"{cfg.name}[{start_index}-{end_index}]",
            unit="条",
            position=thread_id - 1,
        )

        logged_write_error = False
        try:
            with get_session_local()() as write_session:
                disease_repo = CTRTrialsDiseasesRepository(write_session)
                for row in rows:
                    (
                        registration_number,
                        target_disease,
                        target_disease_en,
                        target_disease_code,
                        target_disease_code_en,
                    ) = (c.strip() for c in row[:5])
                    if not registration_number:
                        error += 1
                        pbar.update(1)
                        continue

                    try:
                        if target_disease or target_disease_en:
                            if disease_repo.insert(
                                registration_number=registration_number,
                                target_disease=target_disease,
                                target_disease_en=target_disease_en,
                                target_disease_code=target_disease_code,
                                target_disease_code_en=target_disease_code_en,
                            ):
                                inserted += 1
                            else:
                                skipped += 1
                    except Exception as exc:
                        error += 1
                        if not logged_write_error:
                            logger.error(
                                "  线程 %d registration_number=%s 写入异常（同线程后续失败仅计数）: %s",
                                thread_id,
                                registration_number,
                                exc,
                                exc_info=True,
                            )
                            logged_write_error = True
                        elif error <= 3:
                            logger.warning(
                                "  线程 %d registration_number=%s 写入失败: %s",
                                thread_id,
                                registration_number,
                                exc,
                            )

                    pbar.update(1)
                    pbar.set_postfix(regno=registration_number[:20] if registration_number else "")

        except Exception as exc:
            logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
            if error == 0:
                error = len(rows)
        finally:
            pbar.close()

        if error > 0 or inserted > 0 or skipped > 0:
            logger.info(
                "  线程 %d 范围 [%d-%d] 完成: 成功=%d 跳过=%d 失败=%d",
                thread_id,
                start_index,
                end_index,
                inserted,
                skipped,
                error,
            )

        return {"inserted": inserted, "skipped": skipped, "error": error}

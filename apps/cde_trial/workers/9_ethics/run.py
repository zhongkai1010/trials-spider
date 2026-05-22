"""伦理委员会信息提取 run 模块。

步骤1: 加载配置和初始化
步骤2: 统计所有记录
步骤3: 任务分配
步骤4: 多线程提取伦理委员会数据
步骤5: 结果汇总和统计
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from apps.cde_trial.constants import APP_NAME
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.json_utils import loads_json_array_dict_items
from common.str_utils import val
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db
from databse.repositories.cde_trials import CDETrialsRepository
from databse.repositories.cde_trials_ethics import CDETrialsEthicsRepository


@dataclass
class EthicsConfig(BrowserConfig, DatabaseConfig):
    """[ethics] 伦理委员会信息提取配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 5
    batch_size: int = 100


class EthicsWorker(BaseWorker):
    """伦理委员会提取 Worker：多线程从 cde_trials 提取伦理信息到 cde_trials_ethics。"""

    SECTION: ClassVar[str] = "ethics"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "ethics"
        name = self.config.get(sec, "name", fallback="伦理委员会信息提取")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_ethics.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=1)
        batch_size = self.config.getint(sec, "batch_size", fallback=100)
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  并发线程数: %d", thread_count)
            self.logger.info("  批量提交条数: %d", batch_size)
        return EthicsConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: EthicsConfig = self.load_config_safe()

        with self.step(2, "统计所有记录"):
            init_db(db_path=cfg.database_path)
            with get_session_local()() as session:
                total_count = CDETrialsRepository(session).count_parsed()
            if total_count <= 0:
                self.logger.info("  无记录，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  记录总数: %d", total_count)

        with self.step(3, "任务分配"):
            task_ranges: List[Tuple[int, int]] = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d，任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(4, "多线程提取伦理委员会数据"):
            results = self._run_thread_fetch(cfg, task_ranges)

        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]

        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _run_thread_fetch(self, cfg: EthicsConfig, task_ranges: List[Tuple[int, int]]) -> List[Dict[str, int]]:
        """在线程池中提交并收集各线程的提取结果。

        Args:
            cfg: worker 配置。
            task_ranges: ``[(start, end), ...]`` 每个任务范围（闭区间）。

        Returns:
            各线程返回的 ``{"inserted":n, "skipped":n, "error":n}`` 列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                EthicsWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        process_id: int,
        cfg: EthicsConfig,
        logger: logging.Logger,
        position: int = 0,
    ) -> Dict[str, int]:
        total = end_index - start_index + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{APP_NAME}-伦理委员会[{start_index}-{end_index}]",
            unit="条",
            position=position,
        )
        rows_upserted = 0
        success_trials = 0
        error_trials = 0
        batch_size = max(1, cfg.batch_size)
        trials_since_commit = 0
        init_db(db_path=cfg.database_path)
        with get_session_local()() as session:
            trials_repo = CDETrialsRepository(session)
            ethics_repo = CDETrialsEthicsRepository(session)
            rows = trials_repo.fetch_parsed_range(
                start_index, total, columns=["registration_number", "ethics_committee_info"]
            )
            for r in rows:
                reg = val(r.get("registration_number"))
                if not reg:
                    error_trials += 1
                    pbar.update(1)
                    continue
                try:
                    items = loads_json_array_dict_items(r.get("ethics_committee_info"))
                    for item in items:
                        name = EthicsWorker._item_str(item, "name")
                        if not name:
                            continue
                        conclusion = EthicsWorker._item_str(item, "review_conclusion")
                        approval = EthicsWorker._item_str(item, "approval_date")
                        ethics_repo.upsert(
                            registration_number=reg,
                            name=name,
                            review_conclusion=conclusion,
                            approval_date=approval,
                            commit=False,
                        )
                        rows_upserted += 1
                    success_trials += 1
                    trials_since_commit += 1
                    if trials_since_commit >= batch_size:
                        session.commit()
                        trials_since_commit = 0
                except Exception as e:
                    error_trials += 1
                    logger.error(
                        "线程 %d: registration_number=%s 处理失败: %s",
                        process_id,
                        reg,
                        e,
                        exc_info=True,
                    )
                pbar.set_postfix(注册号=reg[:20] if reg else "")
                pbar.update(1)

            if trials_since_commit > 0:
                session.commit()
            logger.info(
                "线程 %d: 范围 [%d-%d] 完成，成功试验=%d，失败试验=%d，写入伦理明细行=%d",
                process_id,
                start_index,
                end_index,
                success_trials,
                error_trials,
                rows_upserted,
            )
        pbar.close()

        return {
            "inserted": rows_upserted,
            "skipped": 0,
            "error": error_trials,
        }

    @staticmethod
    def _item_str(item: Dict[str, Any], key: str) -> Optional[str]:
        v = item.get(key)
        if v is None:
            return None
        return val(str(v))

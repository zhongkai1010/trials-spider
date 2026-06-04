"""药品中文匹配 run 模块.

对 trials_drug_name 中 is_manual=0 的记录按区间多线程处理，
调用第三方 API 匹配正式药品通用名，并回写匹配结果。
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
from database.repositories.trials_drug_name import TrialsDrugNameRepository
from database.repositories.trials_standard_drug import TrialStandardDrugRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.cn_match import (
    apply_drug_cn_match_result,
    build_standard_index_for_cn_match,
    call_drug_cn_match_api,
    create_cn_match_api_client,
)


@dataclass
class CnMatchConfig(DatabaseConfig):
    """[cn_match] 药品中文匹配配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    api_key: str = ""
    api_url: str = ""
    api_model: str = "qwen3.5-plus"


class CnMatchWorker(BaseWorker):
    """药品中文匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置.

        Returns:
            解析后的 CnMatchConfig 实例
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_match"
        name = self.config.get(sec, "name", fallback="药品中文匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="drug.cn_match.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        api_key = self.config.get(sec, "api_key", fallback="").strip()
        api_url = self.config.get(sec, "api_url", fallback="").strip()
        api_model = self.config.get(sec, "api_model", fallback="qwen3.5-plus").strip()
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  API URL: %s", api_url)
            self.logger.info("  API KEY 已配置: %s", bool(api_key))
            self.logger.info("  API 模型: %s", api_model)
        return CnMatchConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            api_key=api_key,
            api_url=api_url,
            api_model=api_model,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            api_key = self.require_str(cfg.api_key, "api_key")
            api_url = self.require_str(cfg.api_url, "api_url")

        with self.step(2, "预加载标准药品列表（含 aliases 展开）"):
            standard_index: dict[str, dict[str, Any]] = {}
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standard_list = TrialStandardDrugRepository(session).fetch_all_for_cn_match()
                self.logger.info("  预加载标准药品可匹配名称数: %d", len(standard_list))
                standard_index = build_standard_index_for_cn_match(standard_list)
                self.logger.info("  raw_clean_name 去重索引键数: %d", len(standard_index))
            except Exception as exc:
                raise DatabaseError(
                    "加载标准药品列表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc

        with self.step(3, "创建第三方 API 客户端"):
            client = create_cn_match_api_client(api_key=api_key, api_url=api_url)

        with self.step(4, "获取 cn_match 候选记录总数（is_manual=0）"):
            try:
                with get_session_local()() as session:
                    total_rows = TrialsDrugNameRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(5, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(6, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges, client, standard_index)

        with self.step(7, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = total_rows

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CnMatchConfig,
        task_ranges: list[tuple[int, int]],
        client: Any,
        standard_index: Mapping[str, dict[str, Any]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                CnMatchWorker._process_range,
                start,
                end,
                idx,
                cfg,
                client,
                standard_index,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CnMatchConfig,
        client: Any,
        standard_index: Mapping[str, dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsDrugNameRepository(session)
                rows = repo.fetch_all_non_manual_range(start_idx, total)
                for row in rows:
                    try:
                        record_id = int(row.get("id") or 0)
                        clean_name = str(row.get("clean_name") or "").strip()
                        if not clean_name:
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        if clean_name in standard_index:
                            matched = apply_drug_cn_match_result(
                                repo,
                                record_id=record_id,
                                clean_name=clean_name,
                                api_data={},
                                standard_index=standard_index,
                            )
                            if matched:
                                stats["inserted"] += 1
                            else:
                                stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        api_data = call_drug_cn_match_api(
                            client,
                            clean_name=clean_name,
                            api_model=cfg.api_model,
                        )
                        matched = apply_drug_cn_match_result(
                            repo,
                            record_id=record_id,
                            clean_name=clean_name,
                            api_data=api_data,
                            standard_index=standard_index,
                        )
                        if matched:
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "CN_MATCH 处理失败: id=%s, clean_name=%s, error=%s",
                            row.get("id"),
                            row.get("clean_name"),
                            exc,
                            exc_info=True,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.error(
                "CN_MATCH 子线程处理失败: start=%d end=%d, error=%s",
                start_idx,
                end_idx,
                exc,
                exc_info=True,
            )
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        return stats


if __name__ == "__main__":
    CnMatchWorker.main()

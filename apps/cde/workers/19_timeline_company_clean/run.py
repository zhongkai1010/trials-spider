"""企业名称清洗 run 模块.

对 cde_timeline_accept、cde_timeline_company 两张表中
company_clean_name 字段进行清洗补充。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal

from common.base_worker import BaseWorker
from common.log import Logger
from common.name_classify import classify_name
from common.name_normalize import normalize_name
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.models import CDETimelineAccept, CDETimelineCompany
from database.types import DatabaseConfig
from database.utils import load_database_config

_BATCH_SIZE = 1000
_RecordOutcome = Literal["inserted", "skipped", "error"]


@dataclass
class TimelineCompanyCleanConfig(DatabaseConfig):
    """[timeline_company_clean] 企业名称清洗配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 8


class TimelineCompanyCleanWorker(BaseWorker):
    """企业名称清洗 Worker：对 cde_timeline_accept 和 cde_timeline_company 的 company_clean_name 进行清洗."""

    SECTION: ClassVar[str] = "timeline_company_clean"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        sec = "timeline_company_clean"
        name = self.config.get(sec, "name", fallback="企业名称清洗")
        log_filename = self.config.get(sec, "log_filename", fallback="cde_timeline_company_clean.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
        return TimelineCompanyCleanConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        total_inserted = 0
        total_skipped = 0
        total_errors = 0

        with self.step(2, "清洗 cde_timeline_accept 企业名称"):
            inserted, skipped, errors = self._process_table(cfg, CDETimelineAccept, "company_name", "company_clean_name")
            total_inserted += inserted
            total_skipped += skipped
            total_errors += errors

        with self.step(3, "清洗 cde_timeline_company 企业名称"):
            inserted, skipped, errors = self._process_table(cfg, CDETimelineCompany, "company_name", "company_clean_name")
            total_inserted += inserted
            total_skipped += skipped
            total_errors += errors

        with self.step(4, "汇总结果", end_division=False):
            total = total_inserted + total_skipped + total_errors
            self.logger.info("  总计: {} 条, 更新: {}, 跳过: {}, 错误: {}", total, total_inserted, total_skipped, total_errors)

        return self.make_result(total, total_inserted, total_skipped, total_errors)

    def _process_table(
        self,
        cfg: TimelineCompanyCleanConfig,
        model_cls,
        source_field: str,
        target_field: str,
    ) -> tuple[int, int, int]:
        try:
            init_db(cfg)
            with get_session_local()() as session:
                total_rows = session.query(model_cls.id).count()
                if total_rows <= 0:
                    self.logger.info("  {} 表记录总数: {}", model_cls.__tablename__, total_rows)
                    return 0, 0, 0
                min_row = session.query(model_cls.id).order_by(model_cls.id.asc()).first()
                max_row = session.query(model_cls.id).order_by(model_cls.id.desc()).first()
                min_id = min_row[0] if min_row else 0
                max_id = max_row[0] if max_row else 0
            self.logger.info("  {} 表记录总数: {}", model_cls.__tablename__, total_rows)
            task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)

            results = self._run_thread_fetch(cfg, model_cls, source_field, target_field, task_ranges)
            agg = self.aggregate_thread_results(results)
            return agg["inserted"], agg["skipped"], agg["error"]
        except Exception as exc:
            self.logger.exception("  处理 {} 表失败: {}", model_cls.__tablename__, exc)
            return 0, 0, 1

    def _run_thread_fetch(
        self,
        cfg: TimelineCompanyCleanConfig,
        model_cls,
        source_field: str,
        target_field: str,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                TimelineCompanyCleanWorker._process_range,
                start,
                end,
                idx,
                cfg,
                model_cls,
                source_field,
                target_field,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _clean_company_name(raw_name: str | None) -> str:
        """清洗企业名称：先 normalize 再按语言分类清洗."""
        name = normalize_name(raw_name or "").strip()
        if not name:
            return ""
        category = classify_name(name)
        if category == "cn_pure":
            from apps.company.utils.name_cn_pure import clean_cn_pure_name

            return clean_cn_pure_name(name)
        elif category == "eng_pure":
            from apps.company.utils.name_eng_pure import clean_eng_pure_name

            return clean_eng_pure_name(name)
        elif category == "cn_eng_mixed":
            from apps.company.utils.name_cn_eng_mixed import clean_cn_eng_mixed_name

            return clean_cn_eng_mixed_name(name)
        return name

    @staticmethod
    def _clean_one_entity(row, logger: Logger, source_field: str, target_field: str) -> _RecordOutcome:
        """清洗单条 ORM 记录的企业名称."""
        record_id = int(getattr(row, "id") or 0)
        raw_name = getattr(row, source_field, None) or ""
        if not raw_name.strip():
            return "skipped"

        try:
            new_clean_name = TimelineCompanyCleanWorker._clean_company_name(raw_name)
            if not new_clean_name:
                return "skipped"
            old_clean_name = getattr(row, target_field, None) or ""
            if new_clean_name == old_clean_name:
                return "skipped"

            setattr(row, target_field, new_clean_name)
            return "inserted"
        except Exception as exc:
            logger.exception("企业名称清洗失败: id={}, name={}, error={}", record_id, raw_name, exc)
            return "error"

    @staticmethod
    def _process_range(
        start_id: int,
        end_id: int,
        thread_id: int,
        cfg: TimelineCompanyCleanConfig,
        model_cls,
        source_field: str,
        target_field: str,
        logger: Logger,
        position: int = 0,
        worker_name: str = "企业名称清洗",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_id - start_id + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[id:{start_id}-{end_id}]",
            unit="条",
            position=position,
            leave=False,
        )
        last_id = start_id - 1
        try:
            while last_id < end_id:
                with session_scope(cfg) as session:
                    entities = session.query(model_cls).filter(model_cls.id > last_id, model_cls.id <= end_id).order_by(model_cls.id.asc()).limit(_BATCH_SIZE).all()
                    if not entities:
                        break
                    for row in entities:
                        last_id = int(getattr(row, "id") or last_id)
                        outcome = TimelineCompanyCleanWorker._clean_one_entity(row, logger, source_field, target_field)
                        stats[outcome] += 1
                        with _lock:
                            pbar.update(1)
                    session.flush()
                if len(entities) < _BATCH_SIZE:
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

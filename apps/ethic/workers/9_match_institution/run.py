"""伦理委员会匹配机构 run 模块.

将 trials_ethic_committee 中 is_manual=0 的记录，
用 clean_name 与 trials_institution 匹配
（clean_name 相等或 aliases 包含该 clean_name），
匹配成功则同步 name/clean_name/省市区地址；
目标 (name, clean_name) 冲突时合并 aliases 并删除冗余记录。
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.ethic.trials_ethic_committee import TrialEthicCommitteeRepository
from database.repositories.institution.trials_institution import TrialInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


def _split_items(items: list[int], parts: int) -> list[list[int]]:
    """将 ID 列表按线程数均匀切分。"""
    if not items:
        return []
    parts = max(1, parts)
    chunk_size = max(1, (len(items) + parts - 1) // parts)
    return [items[start : start + chunk_size] for start in range(0, len(items), chunk_size)]


@dataclass
class MatchInstitutionConfig(DatabaseConfig):
    """[match_institution] 伦理委员会匹配机构配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    institution_database_path: str = ""


class MatchInstitutionWorker(BaseWorker):
    """伦理委员会匹配机构 Worker。"""

    SECTION: ClassVar[str] = "match_institution"

    def load_config(self) -> MatchInstitutionConfig:
        """加载 [match_institution] 配置.

        Returns:
            解析后的 MatchInstitutionConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="伦理委员会匹配机构")
        log_filename = self.config.get(self.section, "log_filename", fallback="ethic.match_institution.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=20)
        institution_database_path = self.config.get(self.section, "institution_database_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  伦理库路径: {}", db_cfg.database_path)
            self.logger.info("  机构库路径: {}", institution_database_path)
        return MatchInstitutionConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            institution_database_path=institution_database_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
            institution_database_path = self.require_str(
                cfg.institution_database_path,
                "institution_database_path",
            )

        with self.step(2, "获取 trials_ethic_committee 中 is_manual=0 的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialEthicCommitteeRepository(session).count_all_non_manual()
            except Exception as exc:
                raise DatabaseError(
                    "查询伦理委员会标准表记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(3, "构建机构匹配索引"):
            try:
                inst_cfg = DatabaseConfig(
                    database_path=institution_database_path,
                    use_wal_mode=cfg.use_wal_mode,
                    busy_timeout_ms=cfg.busy_timeout_ms,
                )
                with session_scope(inst_cfg) as session:
                    match_index = TrialInstitutionRepository(session).build_match_index()
            except Exception as exc:
                raise DatabaseError(
                    "构建机构匹配索引失败",
                    context={"institution_database_path": institution_database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  机构匹配索引数量: {}", len(match_index))

        with self.step(4, "划分任务范围"):
            try:
                with get_session_local()() as session:
                    candidate_ids = TrialEthicCommitteeRepository(session).fetch_all_non_manual_ids()
            except Exception as exc:
                raise DatabaseError(
                    "查询伦理委员会标准表 ID 列表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            task_ranges = _split_items(candidate_ids, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))

        with self.step(5, "多线程匹配"):
            results = self._run_thread_match(cfg, task_ranges, match_index)

        with self.step(6, "合并写入 trials_ethic_committee"):
            all_matches: list[dict[str, Any]] = []
            match_skipped = 0
            match_error = 0
            for result in results:
                all_matches.extend(result.get("matches", []))
                match_skipped += int(result.get("skipped", 0))
                match_error += int(result.get("error", 0))
            self.logger.info("  匹配命中数: {}", len(all_matches))
            try:
                with session_scope(cfg) as session:
                    updated, merged_deleted, apply_skipped = TrialEthicCommitteeRepository(session).apply_institution_matches_with_merge(all_matches)
            except Exception as exc:
                raise DatabaseError(
                    "合并写入伦理委员会标准表失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  更新主记录数: {}", updated)
            self.logger.info("  合并删除冗余记录数: {}", merged_deleted)
            self.logger.info("  写入跳过数: {}", apply_skipped)

        with self.step(7, "汇总结果", end_division=False):
            inserted = updated
            skipped = match_skipped + apply_skipped
            error = match_error
            total = inserted + skipped + error

        return self.make_result(total, inserted, skipped, error)

    def _run_thread_match(
        self,
        cfg: MatchInstitutionConfig,
        task_ranges: list[list[int]],
        match_index: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            return executor.submit(
                MatchInstitutionWorker._process_range,
                rng,
                idx,
                cfg,
                match_index,
                self.logger,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        candidate_ids: list[int],
        thread_id: int,
        cfg: MatchInstitutionConfig,
        match_index: dict[str, dict[str, Any]],
        logger: Logger,
        position: int = 0,
        worker_name: str = "匹配机构",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, Any]:
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        matches: list[dict[str, Any]] = []
        skipped = 0
        error = 0
        total = len(candidate_ids)
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{total}条]",
            unit="条",
            position=position,
            leave=False,
        )
        try:
            with session_scope(cfg) as session:
                repo = TrialEthicCommitteeRepository(session)
                rows = repo.fetch_by_ids(candidate_ids)
                for row in rows:
                    try:
                        record_id = int(row.get("id") or 0)
                        clean_name = str(row.get("clean_name") or "").strip()
                        if not clean_name:
                            skipped += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        matched_inst = match_index.get(clean_name)
                        if matched_inst:
                            matches.append(
                                {
                                    "record_id": record_id,
                                    "old_name": str(row.get("name") or "").strip(),
                                    "old_clean_name": clean_name,
                                    "old_aliases": str(row.get("aliases") or ""),
                                    "name": matched_inst["name"],
                                    "clean_name": matched_inst["clean_name"],
                                    "province": matched_inst["province"],
                                    "city": matched_inst["city"],
                                    "district": matched_inst["district"],
                                    "address": matched_inst["address"],
                                }
                            )
                        else:
                            skipped += 1
                    except Exception as exc:
                        error += 1
                        logger.exception(
                            "MATCH_INSTITUTION 处理失败: id={}, clean_name={}, error={}",
                            row.get("id"),
                            row.get("clean_name"),
                            exc,
                        )
                    with _lock:
                        pbar.update(1)
        except Exception as exc:
            logger.exception("MATCH_INSTITUTION 子线程处理失败: rows={}, error={}", total, exc)
            error += 1
        finally:
            with _lock:
                pbar.close()
        return {"matches": matches, "skipped": skipped, "error": error, "inserted": 0}


if __name__ == "__main__":
    MatchInstitutionWorker.main()

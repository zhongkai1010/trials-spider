"""中文匹配 run 模块."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from common.address import RegionJson, load_region_json
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution import TrialInstitutionRepository
from database.repositories.trials_institution_name import TrialsInstitutionNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.cn_match import build_region_fallback_update
from utils.utils import build_standard_index_for_cn_match


@dataclass
class CNMatchConfig(DatabaseConfig):
    """[cn_match] 中文匹配配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    update_batch_size: int = 1000
    standard_address_json_file: str = ""
    cde_trial_db_path: str = ""
    cfdi_db_path: str = ""
    ctr_db_path: str = ""
    standard_file: str = ""


class CnMatchWorker(BaseWorker):
    """中文匹配 Worker。"""

    SECTION: ClassVar[str] = "cn_match"

    def load_config(self) -> Any:
        """加载 cn_match 节点配置。

        Returns:
            解析后的 ``CNMatchConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "cn_match"
        name = self.config.get(sec, "name", fallback="中文匹配")
        log_filename = self.config.get(sec, "log_filename", fallback="cn_match.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        update_batch_size = self.config.getint(sec, "update_batch_size", fallback=1000)
        standard_address_json_file = self.config.get(sec, "standard_address_json_file", fallback="")
        cde_trial_db_path = self.config.get("institution", "cde_trial_db_path", fallback="")
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  日志文件名: {}", log_filename)
            self.logger.info("  启用状态: {}", enabled)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  批量更新条数: {}", max(1, update_batch_size))
            self.logger.info("  标准地址解析文件路径: {}", standard_address_json_file)
        return CNMatchConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            update_batch_size=max(1, update_batch_size),
            standard_address_json_file=standard_address_json_file,
            cde_trial_db_path=cde_trial_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行中文标准机构匹配主流程。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "预加载标准机构列表（含 aliases 展开）"):
            standard_index: dict[str, dict[str, object]] = {}
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    standard_list = TrialInstitutionRepository(session).fetch_all_for_cn_match()
                self.logger.info("  预加载标准机构可匹配名称数: {}", len(standard_list))
                standard_index = build_standard_index_for_cn_match(standard_list)
                del standard_list
                self.logger.info("  raw_clean_name 去重索引键数: {}", len(standard_index))
            except Exception as exc:
                raise DatabaseError(
                    "加载标准机构列表失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc

        with self.step(3, "加载标准地址解析用 region JSON（省/市/区）"):
            standard_region_json: RegionJson | None = None
            if cfg.standard_address_json_file:
                addr_json_path = Path(cfg.standard_address_json_file)
                if addr_json_path.exists():
                    standard_region_json = load_region_json(addr_json_path)
                    self.logger.info("  标准地址解析文件已加载: {}", addr_json_path)
                else:
                    self.logger.warning(
                        "  标准地址解析文件不存在，跳过加载: {}",
                        addr_json_path,
                    )

        with self.step(4, "获取 cn_match 候选记录总数并确保索引"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsInstitutionNameRepository(session)
                    repo.ensure_cn_match_indexes()
                    total_rows = repo.count_candidates(category="cn_pure", is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(5, "按 clean_name 分组批量标准匹配"):
            standard_result = self._run_standard_group_match(cfg, standard_index)
            self.logger.info(
                "  标准匹配命中分组: {}, 写回记录: {}, 失败记录: {}",
                standard_result["matched_groups"],
                standard_result["inserted"],
                standard_result["error"],
            )

        with self.step(6, "获取剩余待地址回退记录数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    repo = TrialsInstitutionNameRepository(session)
                    remaining_rows = repo.count_candidates(category="cn_pure", is_manual=0)
                    min_id, max_id = repo.fetch_candidate_id_bounds(category="cn_pure", is_manual=0)
            except Exception as exc:
                raise DatabaseError(
                    "查询剩余候选记录总数失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  剩余待处理记录总数: {}", remaining_rows)
            self.logger.info("  剩余记录 id 范围: {}-{}", min_id, max_id)

        with self.step(7, "多线程处理剩余地址回退"):
            if remaining_rows <= 0 or standard_region_json is None:
                if standard_region_json is None:
                    self.logger.info("  未配置标准地址 JSON，跳过地址回退")
                fallback_results: list[dict[str, int]] = []
            else:
                task_ranges = self.split_task_ranges(max_id - min_id + 1, cfg.thread_count, start_index=min_id)
                self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
                fallback_results = self._run_region_fallback_fetch(cfg, task_ranges, standard_region_json)

        with self.step(8, "汇总结果", end_division=False):
            fallback_agg = self.aggregate_thread_results(fallback_results)
            inserted = standard_result["inserted"] + fallback_agg["inserted"]
            error = standard_result["error"] + fallback_agg["error"]
            skipped = max(0, total_rows - inserted - error)
            total = total_rows

        return self.make_result(total, inserted, skipped, error)

    @staticmethod
    def _standard_payload(standard_row: Mapping[str, object]) -> dict[str, object | None]:
        """从标准机构索引行提取可写回字段。"""
        return {
            "new_clean_name": str(standard_row.get("clean_name") or "").strip() or None,
            "country": str(standard_row.get("country") or "").strip() or None,
            "province": str(standard_row.get("province") or "").strip() or None,
            "city": str(standard_row.get("city") or "").strip() or None,
            "district": str(standard_row.get("district") or "").strip() or None,
            "address": str(standard_row.get("address") or "").strip() or None,
        }

    def _run_standard_group_match(
        self,
        cfg: CNMatchConfig,
        standard_index: Mapping[str, dict[str, object]],
    ) -> dict[str, int]:
        """按 clean_name 分组批量写回标准机构命中结果。"""
        stats = {"inserted": 0, "skipped": 0, "error": 0, "matched_groups": 0}
        try:
            with session_scope(cfg) as session:
                repo = TrialsInstitutionNameRepository(session)
                groups = repo.fetch_candidate_clean_name_groups(category="cn_pure", is_manual=0)
                self.logger.info("  候选 clean_name 分组数: {}", len(groups))

                pbar = create_tqdm(
                    total=len(groups),
                    desc=f"{self.worker_name}-标准分组匹配",
                    unit="组",
                    position=0,
                    leave=False,
                )
                try:
                    for group in groups:
                        clean_name = str(group.get("clean_name") or "").strip()
                        count = int(group.get("count") or 0)
                        try:
                            standard_row = standard_index.get(clean_name)
                            if standard_row is None:
                                continue
                            payload = self._standard_payload(standard_row)
                            if not any(payload.values()):
                                continue
                            # 标准机构为人工维护时才置 trials_institution_name.is_manual=1
                            mark_manual = int(standard_row.get("is_manual") or 0) == 1
                            updated = repo.bulk_update_cn_match_by_clean_name(
                                old_clean_name=clean_name,
                                new_clean_name=payload["new_clean_name"],
                                country=payload["country"],
                                province=payload["province"],
                                city=payload["city"],
                                district=payload["district"],
                                address=payload["address"],
                                mark_manual=mark_manual,
                            )
                            stats["inserted"] += updated
                            stats["matched_groups"] += 1
                        except Exception as exc:
                            stats["error"] += count or 1
                            self.logger.exception("CN_MATCH 标准分组处理失败: clean_name={}, error={}", clean_name, exc)
                        finally:
                            pbar.update(1)
                finally:
                    pbar.close()
        except Exception as exc:
            raise DatabaseError(
                "标准机构分组匹配失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc
        return stats

    def _run_region_fallback_fetch(
        self,
        cfg: CNMatchConfig,
        task_ranges: list[tuple[int, int]],
        standard_region_json: RegionJson,
    ) -> list[dict[str, int]]:
        """在线程池中按任务范围并发执行地址回退。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start_idx, end_idx)`` 闭区间列表。
            standard_region_json: 省市区解析 JSON。

        Returns:
            各线程 ``_process_region_fallback_range`` 返回的统计字典列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            """向线程池提交单个区间的处理任务。

            Args:
                executor: ``ThreadPoolExecutor`` 实例。
                idx: 任务序号（从 1 开始）。
                rng: ``(start_idx, end_idx)`` 闭区间。

            Returns:
                ``executor.submit`` 返回的 Future。
            """
            start, end = rng
            return executor.submit(
                CnMatchWorker._process_region_fallback_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                standard_region_json,
                idx - 1,
                self.worker_name,
                pbar_lock,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _flush_region_updates(
        repo: TrialsInstitutionNameRepository,
        updates: list[dict[str, object]],
        stats: dict[str, int],
    ) -> None:
        """批量写入地址回退更新并累加统计。"""
        if not updates:
            return
        updated, skipped = repo.batch_update_location_fields(updates)
        stats["inserted"] += updated
        stats["skipped"] += skipped
        updates.clear()

    @staticmethod
    def _process_region_fallback_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CNMatchConfig,
        logger: Logger,
        standard_region_json: RegionJson,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定区间的地址回退候选记录。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            logger: 子线程日志记录器。
            standard_region_json: 省市区解析 JSON。
            position: tqdm 纵向位置；默认 0。
            worker_name: 进度条前缀名称。
            pbar_lock: 多线程共享的 tqdm 锁；为 None 时新建锁。

        Returns:
            含 inserted、skipped、error 计数的统计字典。
        """
        # region 1. 初始化进度条与统计
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-地址回退线程{thread_id}[id:{start_idx}-{end_idx}]",
            unit="条",
            position=position,
            leave=False,
        )
        # endregion

        # region 2. keyset 拉取剩余候选记录并批量写回地址解析结果
        try:
            with session_scope(cfg) as session:
                repo = TrialsInstitutionNameRepository(session)
                last_id = 0
                processed = 0
                updates: list[dict[str, object]] = []
                while True:
                    limit = min(cfg.update_batch_size, total - processed)
                    if limit <= 0:
                        break
                    rows = repo.fetch_candidates_id_range_after_id(
                        start_id=start_idx,
                        end_id=end_idx,
                        last_id=last_id,
                        limit=limit,
                        category="cn_pure",
                        is_manual=0,
                    )
                    if not rows:
                        break

                    for row in rows:
                        last_id = max(last_id, int(row.get("id") or 0))
                        try:
                            update = build_region_fallback_update(row, standard_region_json)
                            if update is None:
                                stats["skipped"] += 1
                            else:
                                updates.append(update)
                                if len(updates) >= cfg.update_batch_size:
                                    CnMatchWorker._flush_region_updates(repo, updates, stats)
                        except Exception as exc:
                            stats["error"] += 1
                            logger.exception("CN_MATCH 地址回退处理失败: id={}, name={}, error={}", row.get("id"), row.get("name"), exc)
                        finally:
                            processed += 1
                            with _lock:
                                pbar.update(1)

                    if len(rows) < limit:
                        break

                CnMatchWorker._flush_region_updates(repo, updates, stats)
        except Exception as exc:
            logger.exception("CN_MATCH 地址回退子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            with _lock:
                pbar.close()
        # endregion

        return stats


if __name__ == "__main__":
    CnMatchWorker.main()

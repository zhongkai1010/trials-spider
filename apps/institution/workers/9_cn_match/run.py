"""中文匹配 run 模块."""

from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Mapping, Optional, Tuple

from common.address import RegionJson, load_region_json
from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db, session_scope
from databse.repositories.trials_institution_names import TrialsInstitutionNamesRepository
from databse.repositories.trials_standard_institutions import TrialsStandardInstitutionsRepository
from utils.cn_match import apply_standard_match, region_fallback_stats
from utils.utils import build_standard_index_for_cn_match


@dataclass
class CNMatchConfig(DatabaseConfig):
    """[cn_match] 中文匹配配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    standard_address_json_file: str = ""
    cde_db_path: str = ""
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
        standard_address_json_file = self.config.get(sec, "standard_address_json_file", fallback="")
        cde_db_path = self.config.get("institution", "cde_db_path", fallback="")
        cfdi_db_path = self.config.get("institution", "cfdi_db_path", fallback="")
        ctr_db_path = self.config.get("institution", "ctr_db_path", fallback="")
        standard_file = self.config.get("institution", "standard_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  日志文件名: %s", log_filename)
            self.logger.info("  启用状态: %s", enabled)
            self.logger.info("  并发线程数: %d", max(1, thread_count))
            self.logger.info("  标准地址解析文件路径: %s", standard_address_json_file)
        return CNMatchConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            standard_address_json_file=standard_address_json_file,
            cde_db_path=cde_db_path,
            cfdi_db_path=cfdi_db_path,
            ctr_db_path=ctr_db_path,
            standard_file=standard_file,
        )

    def execute(self) -> Dict[str, Any]:
        """执行中文匹配全流程。

        Returns:
            含 ok、total、inserted、skipped、error 等字段的结果字典；
            步骤被中止时返回 ``empty_result()``。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行中文标准机构匹配主流程。

        Returns:
            汇总后的任务结果字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            self.require_str(cfg.database_path, "database_path")

        with self.step(2, "预加载标准机构列表（含 aliases 展开）"):
            standard_index: Dict[str, Dict[str, object]] = {}
            try:
                init_db(db_path=cfg.database_path)
                with get_session_local()() as session:
                    standard_list = TrialsStandardInstitutionsRepository(
                        session
                    ).fetch_all_for_cn_match()
                self.logger.info("  预加载标准机构可匹配名称数: %d", len(standard_list))
                standard_index = build_standard_index_for_cn_match(standard_list)
                del standard_list
                self.logger.info("  raw_clean_name 去重索引键数: %d", len(standard_index))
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
                    self.logger.info("  标准地址解析文件已加载: %s", addr_json_path)
                else:
                    self.logger.warning(
                        "  标准地址解析文件不存在，跳过加载: %s",
                        addr_json_path,
                    )

        with self.step(4, "获取 cn_match 候选记录总数（category=cn_pure 且 is_manual=0）"):
            try:
                init_db(db_path=cfg.database_path)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionNamesRepository(session).count_candidates(
                        category="cn_pure", is_manual=0
                    )
            except Exception as exc:
                raise DatabaseError(
                    "查询候选记录总数失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: %d", total_rows)
            if total_rows <= 0:
                return self.empty_result(ok=True)

        with self.step(5, "根据线程数和处理条数划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: %d, 任务数: %d", cfg.thread_count, len(task_ranges))

        with self.step(6, "多线程按任务范围处理"):
            results = self._run_thread_fetch(cfg, task_ranges, standard_index, standard_region_json)

        with self.step(7, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = total_rows

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: CNMatchConfig,
        task_ranges: List[Tuple[int, int]],
        standard_index: Mapping[str, Dict[str, object]],
        standard_region_json: RegionJson | None,
    ) -> List[Dict[str, int]]:
        """在线程池中按任务范围并发执行中文匹配。

        Args:
            cfg: worker 配置。
            task_ranges: 各线程负责的 ``(start_idx, end_idx)`` 闭区间列表。
            standard_index: 标准机构 ``raw_clean_name`` 索引。
            standard_region_json: 省市区解析 JSON；为 None 时不走地址回退。

        Returns:
            各线程 ``_process_range`` 返回的统计字典列表。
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
                CnMatchWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                standard_index,
                standard_region_json,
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
        cfg: CNMatchConfig,
        logger: logging.Logger,
        standard_index: Mapping[str, Dict[str, object]],
        standard_region_json: RegionJson | None,
        position: int = 0,
        worker_name: str = "中文匹配",
        pbar_lock: Optional[threading.Lock] = None,
    ) -> Dict[str, int]:
        """处理指定区间的 cn_match 候选记录。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号（用于日志与进度条描述）。
            cfg: worker 配置。
            logger: 子线程日志记录器。
            standard_index: 标准机构 ``raw_clean_name`` 索引。
            standard_region_json: 省市区解析 JSON；为 None 时不走地址回退。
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
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=True,
        )
        # endregion

        # region 2. 拉取候选记录并逐条匹配
        try:
            with session_scope(cfg.database_path) as session:
                repo = TrialsInstitutionNamesRepository(session)
                rows = repo.fetch_candidates_range(
                    start_idx, total, category="cn_pure", is_manual=0
                )

                for row in rows:
                    try:
                        record_id: int = row["id"]
                        clean_name = str(row.get("clean_name") or "").strip()

                        # 空 clean_name 直接跳过
                        if not clean_name:
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue

                        matched = apply_standard_match(
                            repo, record_id, standard_index.get(clean_name)
                        )
                        # 标准名命中则计为 inserted
                        if matched:
                            stats["inserted"] += 1
                        elif standard_region_json is None:
                            stats["skipped"] += 1
                        else:
                            # 未命中标准名时尝试地址层级回退
                            _count_processed, outcome = region_fallback_stats(
                                repo,
                                record_id,
                                row,
                                standard_region_json,
                            )
                            if outcome == "updated":
                                stats["inserted"] += 1
                            else:
                                stats["skipped"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.error(
                            "CN_MATCH 处理失败: id=%s, name=%s, error=%s",
                            row.get("id"),
                            row.get("name"),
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
        # endregion

        return stats

"""机构名称规范化 run 模块。"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db, session_scope
from database.repositories.trials_institution_name import TrialsInstitutionNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.name import classify_name, normalize_name


@dataclass
class NormalizeNameConfig(DatabaseConfig):
    """[normalize_name] 机构名称规范化配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20


class NormalizeNameWorker(BaseWorker):
    """机构名称规范化 Worker。"""

    SECTION: ClassVar[str] = "normalize_name"

    def load_config(self) -> Any:
        """加载 normalize_name 节点配置。

        Returns:
            解析后的 NormalizeNameConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "normalize_name"
        name = self.config.get(sec, "name", fallback="机构名称规范化")
        log_filename = self.config.get(sec, "log_filename", fallback="normalize_name.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return NormalizeNameConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤统计、分片并多线程规范化机构名称。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            database_path = self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计待规范化记录总数
        with self.step(2, "获取 trials_institution_name 中 clean_name 为空的记录总数"):
            try:
                init_db(cfg)
                with get_session_local()() as session:
                    total_rows = TrialsInstitutionNameRepository(session).count_pending_normalize()
            except Exception as exc:
                raise DatabaseError(
                    "查询待规范化记录总数失败",
                    context={"database_path": database_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需要处理的记录总数: {}", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 按线程数划分索引区间
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  线程数: {}, 任务数: {}", cfg.thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程按区间规范化名称
        with self.step(4, "多线程按任务范围处理"):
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
        cfg: NormalizeNameConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各索引区间的规范化任务。

        Args:
            cfg: 含 database_path、thread_count 等的配置。
            task_ranges: 各线程负责的 (start_idx, end_idx) 闭区间列表。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        pbar_lock = threading.Lock()

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的规范化任务。"""
            start, end = rng
            return executor.submit(
                NormalizeNameWorker._process_range,
                start,
                end,
                idx,
                cfg,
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
        cfg: NormalizeNameConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "名称规范化",
        pbar_lock: threading.Lock | None = None,
    ) -> dict[str, int]:
        """处理指定行索引闭区间 ``[start_idx, end_idx]`` 的记录。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 database_path 的配置。
            logger: 用于记录单条处理失败的日志器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。
            pbar_lock: 多线程共享的 tqdm 更新锁；为 None 时使用本地锁。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        _lock = pbar_lock if pbar_lock is not None else threading.Lock()
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
            leave=False,
        )
        # endregion
        try:
            # region 2. 按区间拉取待规范化记录并逐条处理
            with session_scope(cfg) as session:
                repo = TrialsInstitutionNameRepository(session)
                rows = repo.fetch_all_names_range(start_idx, total)
                for row in rows:
                    try:
                        record_id_raw = row.get("id")
                        if record_id_raw is None:
                            raise ValueError("记录缺少 id 字段")
                        record_id = int(record_id_raw)
                        name = str(row.get("name") or "").strip()
                        current_clean = str(row.get("clean_name") or "").strip()
                        if not name:
                            # 空名称跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        if current_clean:
                            # 已有 clean_name 跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        clean_name = normalize_name(name)
                        cn = "" if clean_name is None else str(clean_name).strip()
                        if not cn or cn == "无":
                            # 无效 clean_name 跳过
                            stats["skipped"] += 1
                            with _lock:
                                pbar.update(1)
                            continue
                        category = classify_name(name)
                        repo.update_name_clean_name(record_id, cn)
                        repo.update_name_category(record_id, category)
                        stats["inserted"] += 1
                    except Exception as exc:
                        stats["error"] += 1
                        logger.exception(
                            "  名称规范化处理失败: id={}, name={}, error={}",
                            row.get("id"),
                            row.get("name"),
                            exc,
                        )
                    with _lock:
                        pbar.update(1)
            # endregion
        except Exception as exc:
            logger.exception("  名称规范化子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            # region 3. 关闭进度条
            with _lock:
                pbar.close()
            # endregion
        return stats


if __name__ == "__main__":
    NormalizeNameWorker.main()

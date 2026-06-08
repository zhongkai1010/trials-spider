"""CTR 研究者信息清理与映射 run 模块."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.log import Logger
from common.str_utils import classify_name
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.ctr_trial_investigator import CTRTrialInvestigatorRepository
from database.repositories.trials_investigator_name import TrialsInvestigatorNameRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CtrConfig(DatabaseConfig):
    """[ctr] CTR 研究者信息清理配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 20
    ctr_db_path: str = ""


class CtrWorker(BaseWorker):
    """CTR 研究者信息清理与映射 Worker。"""

    SECTION: ClassVar[str] = "ctr"

    def load_config(self) -> Any:
        """加载 ctr 节点配置。

        Returns:
            解析后的 CtrConfig 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "ctr"
        name = self.config.get(sec, "name", fallback="CTR数据研究者信息清理与映射")
        log_filename = self.config.get(sec, "log_filename", fallback="investigator.ctr.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = self.config.getint(sec, "thread_count", fallback=20)
        ctr_db_path = self.config.get("investigator", "ctr_db_path", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  并发线程数: {}", max(1, thread_count))
            self.logger.info("  CTR数据库路径: {}", ctr_db_path)
        return CtrConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            ctr_db_path=ctr_db_path,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤统计、分片并多线程写入研究者名称表。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验数据库路径
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            ctr_db_path = self.require_str(cfg.ctr_db_path, "ctr_db_path")
            self.require_str(cfg.database_path, "database_path")
        # endregion

        # region 步骤2: 统计待处理记录总数
        with self.step(2, "查询 ctr_trial_investigator 总数"):
            try:
                with session_scope(DatabaseConfig(database_path=ctr_db_path)) as session:
                    total_rows = CTRTrialInvestigatorRepository(session).count_processable()
            except Exception as exc:
                raise DatabaseError(
                    "查询 CTR 研究者记录总数失败",
                    context={"ctr_db_path": ctr_db_path},
                    cause=exc,
                ) from exc
            self.logger.info("  需处理记录数: {}", total_rows)
            if total_rows <= 0:
                # 无待处理记录则提前返回
                return self.empty_result(ok=True)
        # endregion

        # region 步骤3: 按线程数划分索引区间
        with self.step(3, "划分任务范围"):
            task_ranges = self.split_task_ranges(total_rows, cfg.thread_count)
            self.logger.info("  切片数量: {}", len(task_ranges))
        # endregion

        # region 步骤4: 多线程按区间处理并 upsert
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
        cfg: CtrConfig,
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交各 CTR 记录区间的处理任务。

        Args:
            cfg: 含 ctr_db_path、database_path 等的配置。
            task_ranges: 各线程负责的 (start_idx, end_idx) 闭区间列表。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个索引区间的处理任务。"""
            start, end = rng
            return executor.submit(
                CtrWorker._process_range,
                start,
                end,
                idx,
                cfg,
                self.logger,
                idx - 1,
                self.worker_name,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_idx: int,
        end_idx: int,
        thread_id: int,
        cfg: CtrConfig,
        logger: Logger,
        position: int = 0,
        worker_name: str = "CTR研究者清理",
    ) -> dict[str, int]:
        """处理指定行索引闭区间 [start_idx, end_idx] 的 CTR 研究者记录。

        Args:
            start_idx: 区间起始行索引（含）。
            end_idx: 区间结束行索引（含）。
            thread_id: 线程编号，用于进度条描述。
            cfg: 含 ctr_db_path、database_path 的配置。
            logger: 用于记录单条写入失败的日志器。
            position: tqdm 纵向位置偏移。
            worker_name: 进度条前缀显示名。

        Returns:
            本区间 inserted、skipped、error 计数。
        """
        stats = {"inserted": 0, "skipped": 0, "error": 0}
        total = end_idx - start_idx + 1
        # region 1. 初始化进度条
        pbar = create_tqdm(
            total=total,
            desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
            unit="条",
            position=position,
        )
        # endregion
        try:
            # region 2. 从 CTR 库按区间拉取可处理记录
            with session_scope(DatabaseConfig(database_path=cfg.ctr_db_path, use_wal_mode=cfg.use_wal_mode, busy_timeout_ms=cfg.busy_timeout_ms)) as read_session:
                rows = CTRTrialInvestigatorRepository(read_session).fetch_processable_range(start_idx, total)
            # endregion

            # region 3. 清洗字段并 upsert 到研究者名称表
            BATCH_SIZE = 5000
            with session_scope(cfg) as write_session:
                names_repo = TrialsInvestigatorNameRepository(write_session)
                batch_count = 0
                for row in rows or []:
                    # region 3a. 用 SAVEPOINT 隔离单行错误，避免回滚整批
                    savepoint = write_session.begin_nested()
                    try:
                    # endregion
                        registration_number = str(row.get("registration_number") or "").strip()
                        institution_name = str(row.get("institution_name") or "").strip()
                        investigator_name = str(row.get("investigator_name") or "").strip()
                        if not registration_number or not institution_name or not investigator_name:
                            # 空关键字段跳过
                            stats["skipped"] += 1
                            pbar.update(1)
                            batch_count += 1
                            continue

                        # upsert 研究者名称映射（不逐行提交，批量统一提交）
                        result = names_repo.upsert(
                            name=investigator_name,
                            clean_name=investigator_name,
                            institution_name=institution_name,
                            institution_clean_name=institution_name,
                            degree=None,
                            title=None,
                            phone=str(row.get("phone") or "").strip() or None,
                            email=str(row.get("email") or "").strip() or None,
                            specialty_name=None,
                            category=classify_name(investigator_name),
                            source="ctr_trial",
                            third_party_id=registration_number,
                            country=str(row.get("country") or "").strip() or None,
                            province=str(row.get("province") or "").strip() or None,
                            city=str(row.get("city") or "").strip() or None,
                            district=str(row.get("district") or "").strip() or None,
                            address=str(row.get("address") or "").strip() or None,
                            is_manual=0,
                            commit=False,
                        )
                        if result in ("inserted", "updated"):
                            stats["inserted"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as exc:
                        # 回滚到 SAVEPOINT，只丢弃当前行，不影响已处理的其他行
                        savepoint.rollback()
                        # 对锁错误单次重试
                        savepoint2 = write_session.begin_nested()
                        try:
                            result = names_repo.upsert(
                                name=investigator_name,
                                clean_name=investigator_name,
                                institution_name=institution_name,
                                institution_clean_name=institution_name,
                                degree=None,
                                title=None,
                                phone=str(row.get("phone") or "").strip() or None,
                                email=str(row.get("email") or "").strip() or None,
                                specialty_name=None,
                                category=classify_name(investigator_name),
                                source="ctr_trial",
                                third_party_id=registration_number,
                                country=str(row.get("country") or "").strip() or None,
                                province=str(row.get("province") or "").strip() or None,
                                city=str(row.get("city") or "").strip() or None,
                                district=str(row.get("district") or "").strip() or None,
                                address=str(row.get("address") or "").strip() or None,
                                is_manual=0,
                                commit=False,
                            )
                            if result in ("inserted", "updated"):
                                stats["inserted"] += 1
                            else:
                                stats["skipped"] += 1
                            pbar.update(1)
                            batch_count += 1
                            continue
                        except Exception:
                            savepoint2.rollback()
                        stats["error"] += 1
                        logger.exception(
                            "  CTR 写入失败: registration_number={}, institution_name={}, investigator_name={}, err={}",
                            row.get("registration_number"),
                            row.get("institution_name"),
                            row.get("investigator_name"),
                            exc,
                        )
                    pbar.update(1)
                    batch_count += 1
                    # region 3b. 每 BATCH_SIZE 行提交一批，减少 fsync 次数
                    if batch_count % BATCH_SIZE == 0:
                        write_session.commit()
                    # endregion
            # endregion
        except Exception as exc:
            logger.exception("CTR 子线程处理失败: start={} end={}, error={}", start_idx, end_idx, exc)
            stats["error"] += 1
        finally:
            # region 4. 关闭进度条
            pbar.refresh()
            pbar.close()
            # endregion
        return stats


if __name__ == "__main__":
    CtrWorker.main()

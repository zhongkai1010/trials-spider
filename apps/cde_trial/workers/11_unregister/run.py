"""注销记录检测 run 模块。

步骤1: 加载配置和初始化
步骤2: 判断 last_updated_count 是否为 0
步骤3: 获取 cde_trial 全表记录并扫描 download_dir
步骤4: 多线程按登记号检测 HTML 是否存在并更新 delete_status
步骤5: 结果汇总和统计
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.cde_trial.constants import APP_NAME, CDE_CONFIG_SECTION, LAST_UPDATED_COUNT_KEY
from apps.cde_trial.utils.db_write import CDE_TRIAL_DB_WRITE_LOCK, retry_commit_session
from apps.cde_trial.utils.file import collect_registration_numbers_from_download_dir
from common.base_worker import BaseWorker
from common.file import read_status_value
from common.log import Logger
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde.cde_trial import CDETrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class UnregisterConfig(DatabaseConfig):
    """[unregister] 注销记录检测配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 10
    batch_size: int = 100
    download_dir: str = ""
    status_file: str = ""


class UnregisterWorker(BaseWorker):
    """注销记录检测 Worker：对照 download_dir 中 HTML 更新 cde_trial.delete_status。"""

    SECTION: ClassVar[str] = "unregister"

    def load_config(self) -> Any:
        """加载 unregister 与 [cde] 公共路径配置。

        Returns:
            ``UnregisterConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="注销记录检测")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_trial_unregister.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = self.config.getint(self.section, "thread_count", fallback=10)
        batch_size = self.config.getint(self.section, "batch_size", fallback=100)
        download_dir = self.config.get(CDE_CONFIG_SECTION, "download_dir", fallback="")
        status_file = self.config.get(CDE_CONFIG_SECTION, "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  下载目录: {}", download_dir)
            self.logger.info("  并发线程数: {}", thread_count)
            self.logger.info("  批量提交条数: {}", batch_size)
        return UnregisterConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=max(1, thread_count),
            batch_size=max(1, batch_size),
            download_dir=download_dir,
            status_file=status_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: UnregisterConfig = self.load_config_safe()
            init_db(cfg)

        with self.step(2, "判断 last_updated_count 是否为 0"):
            status_file_path = Path(cfg.download_dir) / cfg.status_file
            last_updated_count = read_status_value(
                status_file_path,
                LAST_UPDATED_COUNT_KEY,
                self.logger,
                "最后更新的记录个数",
            )
            if last_updated_count is None:
                self.logger.info("  last_updated_count 缺失，跳过本 worker")
                return self.make_result(0, 0, 0, 0)
            if last_updated_count != 0:
                self.logger.info(
                    "  last_updated_count = {}（仅当 = 0 时执行注销检测），跳过本 worker",
                    last_updated_count,
                )
                return self.make_result(0, 0, 0, 0)
            self.logger.info("  last_updated_count = 0，将检测 download_dir 与 cde_trial 全表记录")

        with self.step(3, "获取 cde_trial 全表记录并扫描 download_dir"):
            try:
                with get_session_local()() as session:
                    repo = CDETrialRepository(session)
                    total_count = repo.count_all()
                    if total_count == 0:
                        self.logger.info("  cde_trial 表无记录，跳过")
                        return self.make_result(0, 0, 0, 0)
                    reg_numbers = repo.list_all_registration_numbers()
            except Exception as exc:
                self.logger.exception("  查询 cde_trial 全表失败: {}", exc)
                return self.make_result(0, 0, 0, 1)

            download_path = Path(cfg.download_dir)
            if not download_path.is_dir():
                self.logger.warning("  下载目录不存在: {}，跳过", download_path)
                return self.make_result(0, 0, 0, 1)

            reg_index = collect_registration_numbers_from_download_dir(download_path)
            self.logger.info("  cde_trial 总记录数: {}", total_count)
            self.logger.info("  download_dir 文件名解析登记号数: {}", len(reg_index))

        with self.step(4, "多线程检测 HTML 是否存在并更新 delete_status"):
            task_ranges: list[tuple[int, int]] = self.split_task_ranges(
                len(reg_numbers),
                cfg.thread_count,
                start_index=0,
            )
            self.logger.info("  待处理数量: {}，线程数: {}", len(reg_numbers), len(task_ranges))
            results = self._run_thread_check(cfg, reg_numbers, reg_index, task_ranges)

        with self.step(5, "结果汇总和统计", end_division=False):
            agg = self.aggregate_thread_results(results)
            updated_total = agg["inserted"]
            exists_total = sum(r.get("exists", 0) for r in results)
            deleted_total = sum(r.get("deleted", 0) for r in results)
            self.logger.info("  总记录数: {}", total_count)
            self.logger.info("  已更新 delete_status: {}", updated_total)
            self.logger.info("    存在(1): {}", exists_total)
            self.logger.info("    已删除/不存在(2): {}", deleted_total)
            self.logger.info("  失败: {}", agg["error"])

        return self.make_result(total_count, updated_total, 0, agg["error"])

    def _run_thread_check(
        self,
        cfg: UnregisterConfig,
        reg_numbers: list[str],
        reg_index: set[str],
        task_ranges: list[tuple[int, int]],
    ) -> list[dict[str, int]]:
        """在线程池中提交并收集各线程的注销检测结果。

        Args:
            cfg: worker 配置。
            reg_numbers: 待检测登记号列表（与数据库查询顺序一致）。
            reg_index: download_dir 中存在的登记号集合。
            task_ranges: 各线程负责的索引闭区间。

        Returns:
            各线程统计字典列表。
        """

        def _submit(executor, idx, rng):
            start, end = rng
            return executor.submit(
                UnregisterWorker._process_range,
                start,
                end,
                idx,
                cfg,
                reg_numbers,
                reg_index,
                self.logger,
                position=idx,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        process_id: int,
        cfg: UnregisterConfig,
        reg_numbers: list[str],
        reg_index: set[str],
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """在索引区间内逐条判断 HTML 是否存在并更新 delete_status。

        Args:
            start_index: 区间起始索引（含）。
            end_index: 区间结束索引（含）。
            process_id: 线程编号。
            cfg: worker 配置。
            reg_numbers: 全量待检测登记号。
            reg_index: download_dir 中存在的登记号集合。
            logger: 日志器。
            position: tqdm 纵向位置。

        Returns:
            ``inserted`` 为成功更新条数；``exists`` / ``deleted`` 为状态分布。
        """
        slice_reg = reg_numbers[start_index : end_index + 1]
        if not slice_reg:
            return {"inserted": 0, "skipped": 0, "error": 0, "exists": 0, "deleted": 0}

        pbar = create_tqdm(
            total=len(slice_reg),
            desc=f"{APP_NAME}-注销[{start_index}-{end_index}]",
            unit="条",
            position=position,
            leave=False,
        )
        updated_count = 0
        exists_count = 0
        deleted_count = 0
        error_count = 0
        exists_regs: list[str] = []
        deleted_regs: list[str] = []

        init_db(cfg)
        try:
            # 内存比对：仅查登记号是否在 download_dir 文件名集合中，不写库
            for reg_no in slice_reg:
                if reg_no in reg_index:
                    exists_regs.append(reg_no)
                else:
                    deleted_regs.append(reg_no)
                pbar.update(1)

            with get_session_local()() as session:
                repo = CDETrialRepository(session)
                try:
                    with CDE_TRIAL_DB_WRITE_LOCK:
                        if exists_regs:
                            repo.bulk_update_delete_status(exists_regs, 1, commit=False)
                        if deleted_regs:
                            repo.bulk_update_delete_status(deleted_regs, 2, commit=False)
                        retry_commit_session(session, cfg, desc=f"cde_trial_unregister 线程{process_id}")
                    updated_count = len(exists_regs) + len(deleted_regs)
                    exists_count = len(exists_regs)
                    deleted_count = len(deleted_regs)
                except Exception as exc:
                    error_count = len(slice_reg)
                    session.rollback()
                    logger.exception("  线程 {} 批量更新 delete_status 失败: {}", process_id, exc)
        finally:
            pbar.close()

        logger.info(
            "  线程 {}: 范围 [{}-{}] 完成，更新={}，存在={}，已删除={}，失败={}",
            process_id,
            start_index,
            end_index,
            updated_count,
            exists_count,
            deleted_count,
            error_count,
        )
        return {
            "inserted": updated_count,
            "skipped": 0,
            "error": error_count,
            "exists": exists_count,
            "deleted": deleted_count,
        }


if __name__ == "__main__":
    UnregisterWorker.main()

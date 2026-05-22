"""ChiCTR 文件归档 run 模块.
步骤1: 加载配置和初始化
步骤2: 读取下载目录 html 文件
步骤3: 划分任务范围（无文件时仅重置 is_parsed）
步骤4: 多线程执行归档
步骤5: 重置 ctr_trials_details.is_parsed
步骤6: 汇总结果
"""
from __future__ import annotations
import logging
import shutil
from dataclasses import asdict, dataclass
from multiprocessing import cpu_count
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS, ValidationError
from common.file import get_html_files
from common.tqdm import create_tqdm
from apps.chictr.utils.file import extract_registration_number
from databse.base import session_scope
from databse.repositories.ctr_trials_details import CTRTrialsDetailsRepository

@dataclass
class ArchiveConfig(DatabaseConfig):
    """[archive] 文件归档配置."""
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: Optional[int] = None

class ArchiveWorker(BaseWorker):
    """文件归档 Worker：将下载目录 html 移至 archive_dir 并重置 is_parsed。"""
    SECTION: ClassVar[str] = "archive"
    def load_config(self) -> Any:
        """加载 archive 与 [chictr] 节点配置。
        Returns:
            ``ArchiveConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "archive"
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        name = self.config.get(sec, "name", fallback="文件归档")
        log_filename = self.config.get(sec, "log_filename", fallback="chictr_archive.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count: Optional[int] = None
        else:
            thread_count = max(1, int(raw_tc))
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  归档目录: %s", archive_dir)
            self.logger.info(
                "  线程数: %s",
                thread_count if thread_count is not None else "自动",
            )
        return ArchiveConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行归档全流程。
        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _effective_thread_count(self, cfg: ArchiveConfig) -> int:
        """解析实际使用的线程数。
        Args:
            cfg: 含 thread_count 的归档配置；为 None 时使用 CPU 核数。
        Returns:
            至少为 1 的线程数。
        """
        if cfg.thread_count is None:
            return max(1, cpu_count() or 1)
        return max(1, int(cfg.thread_count))

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 枚举文件 → 分片归档 → 重置 is_parsed → 汇总。
        Returns:
            含 total、inserted、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验下载目录
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            download_dir = Path(self.require_str(cfg.download_dir, "download_dir")).resolve()
            if not download_dir.is_dir():
                raise ValidationError(
                    "下载目录不存在或不是目录",
                    context={"download_dir": str(download_dir)},
                )
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  归档目录: %s", cfg.archive_dir or "")
        # endregion

        # region 步骤2: 读取下载目录 html 文件
        raw_files: Optional[List[Path]] = None
        file_list: List[Path] = []
        total_files = 0
        with self.step(2, "读取下载目录 html 文件"):
            raw_files = get_html_files(download_dir)
            if not raw_files:
                self.logger.info("  没有需要归档的 html 文件")
            else:
                file_list = sorted(raw_files, key=lambda p: p.name)
                total_files = len(file_list)
                self.logger.info("  文件总数: %d", total_files)
        # endregion
        if not raw_files:
            # region 步骤3: 无文件时仅重置 is_parsed
            with self.step(3, "重置 ctr_trials_details.is_parsed", end_division=False):
                rows_updated = self._reset_all_is_parsed(cfg)
                self.logger.info("  已更新 is_parsed=0 的记录数: %d", rows_updated)
            # endregion
            return self.empty_result(ok=True)

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            thread_count = self._effective_thread_count(cfg)
            task_ranges = self.split_task_ranges(total_files, thread_count, start_index=0)
            self.logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程执行归档
        with self.step(4, "多线程执行归档"):
            results = self._run_thread_fetch(cfg, task_ranges, file_list)
        # endregion

        # region 步骤5: 重置 ctr_trials_details.is_parsed
        with self.step(5, "重置 ctr_trials_details.is_parsed"):
            rows_updated = self._reset_all_is_parsed(cfg)
            self.logger.info("  已更新 is_parsed=0 的记录数: %d", rows_updated)
        # endregion

        # region 步骤6: 汇总结果
        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = sum(int(r.get("total_processed", 0)) for r in results)
            self.logger.info("  归档处理文件数: %d", total)
            self.logger.info("  归档成功: %d", agg["inserted"])
            self.logger.info("  归档失败: %d", agg["error"])
        # endregion
        return self.make_result(total, agg["inserted"], 0, agg["error"])

    def _reset_all_is_parsed(self, cfg: ArchiveConfig) -> int:
        """将全部 ctr_trials_details.is_parsed 置 0。
        Args:
            cfg: 含 database_path 的配置。
        Returns:
            更新的行数。
        Raises:
            DatabaseError: 数据库更新失败时抛出。
        """
        try:
            with session_scope(cfg.database_path) as session:
                return CTRTrialsDetailsRepository(session).reset_all_is_parsed()
        except Exception as exc:
            raise DatabaseError(
                "重置 is_parsed 失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _run_thread_fetch(
        self,
        cfg: ArchiveConfig,
        task_ranges: List[Tuple[int, int]],
        file_list: List[Path],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各文件索引区间的归档任务。
        Args:
            cfg: 归档配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
            file_list: 待归档的 html 文件路径列表。
        Returns:
            各线程返回的统计字典列表。
        """
        def _submit(executor, idx, rng):
            """向线程池提交单个文件索引区间的归档任务。"""
            start, end = rng
            return executor.submit(
                ArchiveWorker._process_file_range,
                start,
                end,
                idx,
                cfg,
                file_list,
                self.logger,
                idx - 1,
            )

        return self.run_thread_pool(
            task_ranges, _submit, self._effective_thread_count(cfg)
        )

    @staticmethod
    def _process_file_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: ArchiveConfig,
        file_list: List[Path],
        logger: logging.Logger,
        position: int = 0,
    ) -> Dict[str, int]:
        """按索引闭区间迁移 file_list 中的 html 到 archive_dir/登记号/。
        Args:
            start_index: 区间起始文件索引（含）。
            end_index: 区间结束文件索引（含）。
            thread_id: 线程编号。
            cfg: 含 archive_dir 的归档配置。
            file_list: 待迁移的 html 文件路径列表。
            logger: 用于记录单文件迁移失败的日志器。
            position: tqdm 纵向位置偏移。
        Returns:
            total_processed、inserted（成功）、error 等计数。
        """
        total_processed = 0
        success = 0
        error = 0
        if start_index > end_index or start_index >= len(file_list):
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

        # region 1. 初始化进度条与归档目录
        end_clamped = min(end_index, len(file_list) - 1)
        slice_count = end_clamped - start_index + 1
        pbar = create_tqdm(
            total=slice_count,
            desc=f"{cfg.name}[{start_index}-{end_clamped}]",
            unit="文件",
            position=position,
        )
        archive_dir = Path(cfg.archive_dir or "").resolve()
        if not archive_dir.as_posix().strip():
            logger.warning("  线程 %d 归档目录未配置", thread_id)
            pbar.close()
            return {
                "total_processed": slice_count,
                "inserted": 0,
                "skipped": 0,
                "error": slice_count,
            }
        # endregion

        # region 2. 逐文件提取登记号并迁移到归档目录
        try:
            for i in range(start_index, end_clamped + 1):
                if i >= len(file_list):
                    break
                total_processed += 1
                file_path = file_list[i]
                filename = file_path.name
                regno = extract_registration_number(filename)
                if not regno:
                    error += 1
                    pbar.update(1)
                    continue
                target_dir = archive_dir / regno
                target_path = target_dir / filename
                try:
                    target_dir.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(file_path), str(target_path))
                    success += 1
                    pbar.set_postfix(regno=regno[:20])
                except (OSError, shutil.Error) as exc:
                    logger.warning("  线程 %d 迁移失败 %s: %s", thread_id, filename, exc)
                    error += 1
                pbar.update(1)
        finally:
            pbar.close()
        # endregion
        return {
            "total_processed": total_processed,
            "inserted": success,
            "skipped": 0,
            "error": error,
        }

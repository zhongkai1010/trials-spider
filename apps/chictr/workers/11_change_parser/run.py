"""ChiCTR 历史版本详情解析 run 模块.

步骤1: 加载配置和初始化
步骤2: 读取历史版本 html 文件
步骤3: 划分任务范围
步骤4: 多线程解析历史版本详情
步骤5: 迁移文件到归档目录
步骤6: 汇总结果
"""

from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.chictr.utils.file import extract_history_version_date, extract_registration_number
from apps.chictr.utils.parser_history import parse_history_detail_html
from common.base_worker import BaseWorker
from common.config import load_thread_count
from common.exceptions import ValidationError
from common.file import get_html_files
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.chictr.ctr_trial_change_detail import CTRTrialChangeDetailRepository
from database.types import DatabaseConfig
from database.utils import load_database_config

# 批量写入阈值：达到该数量后调用 batch_insert_or_replace 提交一次
BATCH_SIZE = 500


@dataclass
class ChangeParserConfig(DatabaseConfig):
    """[change_parser] 历史版本详情解析配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    archive_dir: str = ""
    history_download_dir: str = ""
    thread_count: int | None = None


class ChangeParserWorker(BaseWorker):
    """历史版本详情解析 Worker：解析 html 写入 ctr_trial_change_detail 并归档文件。"""

    SECTION: ClassVar[str] = "change_parser"

    def load_config(self) -> Any:
        """加载 change_parser 与 [chictr] 节点配置。

        Returns:
            ``ChangeParserConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        download_dir = self.config.get("chictr", "download_dir", fallback="")
        archive_dir = self.config.get("chictr", "archive_dir", fallback="")
        history_download_dir = self.config.get("chictr", "history_download_dir", fallback="")
        name = self.config.get(self.section, "name", fallback="历史版本详情解析")
        log_filename = self.config.get(self.section, "log_filename", fallback="chictr_change_parser.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        thread_count = load_thread_count(self.config, self.section, allow_none=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  历史版本下载目录: {}", history_download_dir)
            self.logger.info(
                "  线程数: {}",
                thread_count if thread_count is not None else "自动",
            )
        return ChangeParserConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            archive_dir=archive_dir,
            history_download_dir=history_download_dir,
            thread_count=thread_count,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 枚举文件 → 分片解析 → 归档迁移 → 汇总。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        # region 步骤1: 加载配置并校验历史版本下载目录
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            history_download_dir = Path(self.require_str(cfg.history_download_dir, "history_download_dir")).resolve()
            if not history_download_dir.is_dir():
                raise ValidationError(
                    "历史版本下载目录不存在或不是目录",
                    context={"history_download_dir": str(history_download_dir)},
                )
            self.logger.info("  历史版本下载目录: {}", history_download_dir)
        # endregion

        # region 步骤2: 读取历史版本 html 文件
        with self.step(2, "读取历史版本 html 文件"):
            raw_files = get_html_files(history_download_dir)
            if not raw_files:
                self.logger.info("  没有需要解析的 html 文件")
                return self.empty_result(ok=True)

            file_list: list[Path] = sorted(raw_files, key=lambda p: p.name)
            total_files = len(file_list)
            self.logger.info("  文件总数: {}", total_files)
        # endregion

        # region 步骤3: 划分任务范围
        with self.step(3, "划分任务范围"):
            thread_count = self._effective_thread_count(cfg.thread_count)
            task_ranges = self.split_task_ranges(total_files, thread_count, start_index=0)
            self.logger.info("  线程数: {}, 任务数: {}", thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程解析历史版本详情
        with self.step(4, "多线程解析历史版本详情"):
            results = self._run_thread_fetch(cfg, task_ranges, file_list)
        # endregion

        # region 步骤5: 迁移文件到归档目录
        with self.step(5, "迁移文件到归档目录"):
            migrate_success, migrate_error = self._migrate_to_archive(cfg, file_list)
            self.logger.info("  迁移成功: {}, 失败: {}", migrate_success, migrate_error)
        # endregion

        # region 步骤6: 汇总结果
        with self.step(6, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = sum(r.get("total_processed", 0) for r in results)
            self.logger.info("  总处理数: {}", total)
            self.logger.info("  写入: {}, 跳过: {}, 失败: {}", agg["inserted"], agg["skipped"], agg["error"])
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ChangeParserConfig,
        task_ranges: list[tuple[int, int]],
        file_list: list[Path],
    ) -> list[dict[str, int]]:
        """在线程池中提交各文件索引区间的解析任务。

        Args:
            cfg: 解析配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
            file_list: 待解析的 html 文件路径列表。

        Returns:
            各线程返回的统计字典列表。
        """

        def _submit(executor, idx, rng):
            """向线程池提交单个文件索引区间的解析任务。"""
            start, end = rng
            return executor.submit(
                ChangeParserWorker._process_file_range,
                start,
                end,
                idx,
                cfg,
                file_list,
                self.logger,
                idx - 1,
            )

        return self.run_thread_pool(
            task_ranges,
            _submit,
            self._effective_thread_count(cfg.thread_count),
        )

    def _migrate_to_archive(self, cfg: ChangeParserConfig, file_list: list[Path]) -> tuple[int, int]:
        """将已解析的历史版本 html 迁移到 archive_dir/登记号/。

        Args:
            cfg: 含 archive_dir 的配置。
            file_list: 待迁移的文件路径列表。

        Returns:
            (migrate_success, migrate_error) 成功与失败计数。
        """
        archive_dir = Path(cfg.archive_dir or "").resolve()
        if not archive_dir.as_posix().strip():
            self.logger.warning("  归档目录未配置，跳过迁移")
            return 0, 0
        if not archive_dir.is_dir():
            self.logger.warning("  归档目录不存在: {}，跳过迁移", archive_dir)
            return 0, 0

        # region 逐文件提取登记号并迁移
        migrate_success = 0
        migrate_error = 0
        with self.tqdm_console_guard():
            pbar = create_tqdm(total=len(file_list), desc="历史版本归档", unit="文件")
            try:
                for file_path in file_list:
                    regno = extract_registration_number(file_path.name)
                    if not regno:
                        # 文件名无法提取登记号记为失败
                        migrate_error += 1
                        pbar.update(1)
                        continue
                    target_dir = archive_dir / regno
                    target_path = target_dir / file_path.name
                    try:
                        target_dir.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(file_path), str(target_path))
                        migrate_success += 1
                    except (OSError, shutil.Error) as exc:
                        self.logger.warning("  迁移失败 {}: {}", file_path.name, exc)
                        migrate_error += 1
                    pbar.update(1)
            finally:
                pbar.close()
        # endregion
        return migrate_success, migrate_error

    @staticmethod
    def _process_file_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: ChangeParserConfig,
        file_list: list[Path],
        logger: Logger,
        position: int = 0,
    ) -> dict[str, int]:
        """按索引闭区间解析 file_list 中的历史版本 html 并写入数据库。

        Args:
            start_index: 区间起始文件索引（含）。
            end_index: 区间结束文件索引（含）。
            thread_id: 线程编号。
            cfg: 含 database_path 的配置。
            file_list: 待解析的 html 文件路径列表。
            logger: 用于记录读取/写入失败的日志器。
            position: tqdm 纵向位置偏移。

        Returns:
            total_processed、inserted、skipped、error 计数。
        """
        total_processed = 0
        inserted = 0
        skipped = 0
        error = 0

        if start_index > end_index or start_index >= len(file_list):
            return {"total_processed": 0, "inserted": 0, "skipped": 0, "error": 0}

        # region 1. 初始化进度条
        end_clamped = min(end_index, len(file_list) - 1)
        slice_count = end_clamped - start_index + 1
        pbar = create_tqdm(
            total=slice_count,
            desc=f"{cfg.name}[{start_index}-{end_clamped}]",
            unit="文件",
            position=position,
        )
        # endregion

        # region 2. 逐文件读取、解析，分批 upsert 到 ctr_trial_change_detail
        batch_records: list[dict] = []
        try:
            with session_scope(cfg) as session:
                details_repo = CTRTrialChangeDetailRepository(session)
                for i in range(start_index, end_clamped + 1):
                    total_processed += 1
                    file_path = file_list[i]
                    try:
                        content = file_path.read_text(encoding="utf-8")
                    except Exception as exc:
                        logger.warning(
                            "  线程 {} 读取文件失败 {}: {}",
                            thread_id,
                            file_path.name,
                            exc,
                        )
                        error += 1
                        pbar.update(1)
                        continue

                    # 解析 html 得到字段 dict
                    data = parse_history_detail_html(content) or {}
                    # 文件名中的登记号与版本日期优先级更高
                    reg_from_file = extract_registration_number(file_path.name)
                    date_from_file = extract_history_version_date(file_path.name)
                    if reg_from_file:
                        data["registration_number"] = reg_from_file
                    if date_from_file:
                        data["last_refreshed_date"] = date_from_file
                    # 登记号为空直接跳过
                    if not (data.get("registration_number") or "").strip():
                        skipped += 1
                        pbar.update(1)
                        continue

                    batch_records.append(data)
                    pbar.set_postfix(登记号=(data.get("registration_number") or "")[:16])

                    # 达到批次阈值则批量提交
                    if len(batch_records) >= BATCH_SIZE:
                        try:
                            written, skip_n = details_repo.batch_insert_or_replace(batch_records)
                            inserted += written
                            skipped += skip_n
                        except Exception as exc:
                            session.rollback()
                            logger.warning(
                                "  线程 {} 批次写入失败，跳过该批 {} 条: {}",
                                thread_id,
                                len(batch_records),
                                exc,
                            )
                            error += len(batch_records)
                        batch_records = []

                    pbar.update(1)

                # 处理剩余记录
                if batch_records:
                    try:
                        written, skip_n = details_repo.batch_insert_or_replace(batch_records)
                        inserted += written
                        skipped += skip_n
                    except Exception as exc:
                        session.rollback()
                        logger.warning(
                            "  线程 {} 批次写入失败，跳过该批 {} 条: {}",
                            thread_id,
                            len(batch_records),
                            exc,
                        )
                        error += len(batch_records)
                    batch_records = []
        finally:
            pbar.close()
        # endregion

        return {
            "total_processed": total_processed,
            "inserted": inserted,
            "skipped": skipped,
            "error": error,
        }


if __name__ == "__main__":
    ChangeParserWorker.main()

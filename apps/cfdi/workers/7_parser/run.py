"""CFDI 数据解析 run 模块.

步骤1: 加载配置和初始化
步骤2: 检查是否可执行
步骤3: 获取待解析 HTML 并划分任务
步骤4: 多线程解析写入
步骤5: 汇总结果
"""

from __future__ import annotations

import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.file import get_file_content
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository
from utils.page import parse_from_html

_ALLOWED_FIELDS = [
    "institution_name",
    "institution_level",
    "address",
    "other_address",
    "contact_person",
    "contact_info",
    "first_registration_time",
    "registration_time",
    "registration_status",
    "registered_specialty_and_principal_investigator",
    "supervision_inspection_info",
]


@dataclass
class ParserConfig(DatabaseConfig):
    """[parser] 数据解析配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    max_download_count: int = 500
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""
    thread_count: int = 4


class ParserWorker(BaseWorker):
    """CFDI 数据解析 Worker：多线程解析 HTML 并更新 cfdi_institutions."""

    SECTION: ClassVar[str] = "parser"

    def load_config(self) -> Any:
        """加载 parser、[cfdi]、[database] 配置.

        Returns:
            解析后的 ``ParserConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "parser"
        name = self.config.get(sec, "name", fallback="数据解析")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_parser.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        raw_tc = self.config.get(sec, "thread_count", fallback="None")
        if raw_tc is None or str(raw_tc).strip().lower() == "none":
            thread_count = os.cpu_count() or 4
            tc_label = f"自动 = {thread_count}"
        else:
            thread_count = max(1, int(raw_tc))
            tc_label = str(thread_count)
        max_download_count = self.config.getint("cfdi", "max_download_count", fallback=500)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        status_file = self.config.get("cfdi", "status_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  解析目录（download_dir）: %s", download_dir)
            self.logger.info("  线程数: %s", tc_label)
        return ParserConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            max_download_count=max_download_count,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
            thread_count=thread_count,
        )

    def execute(self) -> Dict[str, Any]:
        """执行数据解析全流程.

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 前置检查 → 分片 → 多线程解析 → 汇总.

        Returns:
            含 total、inserted、skipped、error 的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            download_dir = Path(cfg.download_dir)
        # endregion

        # region 步骤2: 检查是否可执行
        with self.step(2, "检查是否可执行（is_update=1 且 is_deleted=0 的数量须为 0）"):
            try:
                with session_scope(cfg.database_path) as session:
                    pending_count = CFDIInstitutionsRepository(session).count_not_updated_not_deleted()
            except Exception as exc:
                raise DatabaseError(
                    "查询待更新机构数量失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            if pending_count > 0:
                self.logger.info(
                    "  cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量为 %d，大于 0，跳过本 worker",
                    pending_count,
                )
                return self.make_result(0, 0, 1, 0)
            self.logger.info("  条件满足，继续执行")
        # endregion

        # region 步骤3: 获取待解析 HTML 并划分任务
        with self.step(3, "从下载目录获取 HTML 并分解任务"):
            html_files = [f for f in download_dir.glob("*.html") if f.is_file()]
            registration_numbers = [f.stem for f in html_files]
            total_count = len(registration_numbers)
            if total_count == 0:
                self.logger.info("  下载目录下无 HTML 文件: %s", download_dir)
                return self.make_result(0, 0, 1, 0)
            self.logger.info("  待解析文件数: %d", total_count)
            task_ranges = self.split_task_ranges(total_count, cfg.thread_count, start_index=0)
            self.logger.info("  线程数: %d，任务数: %d", cfg.thread_count, len(task_ranges))
        # endregion

        # region 步骤4: 多线程解析写入
        with self.step(4, "多线程解析写入"):
            results = self._run_thread_fetch(cfg, task_ranges, registration_numbers)
        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            agg = self.aggregate_thread_results(results)
            total = agg["inserted"] + agg["error"]
            self.logger.info("  解析任务: 成功=%d，失败=%d", agg["inserted"], agg["error"])
            self.logger.info("  总处理数: %d", total)
            if total > 0:
                self.logger.info("  总成功率: %.2f%%", agg["inserted"] / total * 100)
        # endregion

        return self.make_result(total, agg["inserted"], agg["skipped"], agg["error"])

    def _run_thread_fetch(
        self,
        cfg: ParserConfig,
        task_ranges: List[Tuple[int, int]],
        registration_numbers: List[str],
    ) -> List[Dict[str, int]]:
        """在线程池中提交各备案号区间的解析任务.

        Args:
            cfg: 含 thread_count、database_path 的配置。
            task_ranges: 各线程负责的 (start, end) 闭区间列表。
            registration_numbers: 全部待解析备案号列表。

        Returns:
            各线程返回的 inserted/skipped/error 统计字典列表。
        """
        def _submit(executor, idx, rng):
            """向线程池提交单个备案号区间的解析任务."""
            start, end = rng
            return executor.submit(
                ParserWorker._process_range,
                start,
                end + 1,
                idx,
                cfg,
                registration_numbers,
                self.logger,
            )

        return self.run_thread_pool(task_ranges, _submit, cfg.thread_count)

    @staticmethod
    def _process_single_institution(
        registration_number: str,
        html_dir: Path,
        repo: CFDIInstitutionsRepository,
        logger: logging.Logger,
    ) -> Tuple[bool, bool]:
        """处理单个机构：读取 HTML、解析并更新数据库.

        Args:
            registration_number: 备案号。
            html_dir: HTML 文件目录。
            repo: 机构 Repository。
            logger: 日志对象。

        Returns:
            (是否成功, 是否跳过)。
        """
        html_file = html_dir / f"{registration_number}.html"
        if not html_file.exists():
            logger.warning("  文件不存在: %s", html_file)
            return False, True

        html_content = get_file_content(str(html_file), encoding="utf-8")
        parsed_data = parse_from_html(html_content, registration_number)
        if not parsed_data:
            return True, False

        update_data: Dict[str, Any] = {
            **{
                field: parsed_data[field]
                for field in _ALLOWED_FIELDS
                if field in parsed_data
            },
            "is_parsed": 1,
        }
        repo.update_institution_data(registration_number, update_data)
        return True, False

    @staticmethod
    def _process_range(
        start_index: int,
        end_index: int,
        thread_id: int,
        cfg: ParserConfig,
        registration_numbers: List[str],
        logger: logging.Logger,
    ) -> Dict[str, int]:
        """按半开区间 [start_index, end_index) 解析备案号对应 HTML.

        Args:
            start_index: 起始偏移（含）。
            end_index: 结束偏移（不含）。
            thread_id: 线程编号。
            cfg: 含 download_dir、database_path 的配置。
            registration_numbers: 全部待解析备案号列表。
            logger: 日志对象。

        Returns:
            inserted（成功）、skipped、error 计数。
        """
        slice_regs = registration_numbers[start_index:end_index]
        if not slice_regs:
            return {"inserted": 0, "skipped": 0, "error": 0}

        html_dir = Path(cfg.download_dir)
        success_count = 0
        error_count = 0
        thread_pbar = create_tqdm(
            total=len(slice_regs),
            desc=f"线程{thread_id}",
            unit="条",
            ncols=120,
            position=thread_id - 1,
            leave=True,
        )
        try:
            with session_scope(cfg.database_path) as session:
                repo = CFDIInstitutionsRepository(session)
                for reg_no in slice_regs:
                    try:
                        success, skipped = ParserWorker._process_single_institution(
                            reg_no,
                            html_dir,
                            repo,
                            logger,
                        )
                        if skipped:
                            error_count += 1
                            logger.warning("  跳过处理: registration_number=%s", reg_no)
                        elif success:
                            success_count += 1
                            logger.info("  处理成功: registration_number=%s", reg_no)
                        else:
                            error_count += 1
                            logger.error("  处理失败: registration_number=%s", reg_no)
                    except Exception as exc:
                        error_count += 1
                        logger.error(
                            "  处理异常: registration_number=%s, error=%s",
                            reg_no,
                            exc,
                            exc_info=True,
                        )
                    thread_pbar.update(1)
        finally:
            thread_pbar.close()

        return {"inserted": success_count, "skipped": 0, "error": error_count}

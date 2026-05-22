"""CFDI 机构变更比较 run 模块.

步骤1: 加载配置和初始化
步骤2: 检查是否可执行
步骤3: 执行机构变更比较
步骤4: 汇总结果
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS
from common.file import get_file_content
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.cfdi_institution_changes import CFDIInstitutionChangesRepository
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository
from utils.page import parse_from_html

_COMPARE_FIELDS = [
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
class ChangeConfig(DatabaseConfig):
    """[change] 机构变更比较配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    max_download_count: int = 500
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""


class ChangeWorker(BaseWorker):
    """CFDI 机构变更比较 Worker：比对 HTML 与库中数据并写入变更表."""

    SECTION: ClassVar[str] = "change"

    def load_config(self) -> Any:
        """加载 change、[cfdi]、[database] 配置.

        Returns:
            解析后的 ``ChangeConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "change"
        name = self.config.get(sec, "name", fallback="机构变更比较")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_change.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        max_download_count = self.config.getint("cfdi", "max_download_count", fallback=500)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        status_file = self.config.get("cfdi", "status_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
        return ChangeConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            max_download_count=max_download_count,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
        )

    def execute(self) -> Dict[str, Any]:
        """执行机构变更比较全流程.

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行：加载配置 → 前置检查 → 比较写入 → 汇总.

        Returns:
            含 total、inserted、skipped、error 的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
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

        # region 步骤3: 执行机构变更比较任务
        with self.step(3, "执行机构变更比较任务"):
            with self.tqdm_console_guard():
                written, err = ChangeWorker._compare_files(cfg, self.logger)
            self.logger.info("  变更比较完成，写入=%d，失败=%d", written, err)
        # endregion

        # region 步骤4: 汇总结果
        with self.step(4, "汇总结果", end_division=False):
            total = written + err
            self.logger.info("  写入: %d，失败: %d，合计: %d", written, err, total)
        # endregion

        return self.make_result(total, written, 0, err)

    @staticmethod
    def _has_diff(old_data: Dict[str, Any], new_data: Dict[str, str]) -> bool:
        """比较库中记录与解析数据是否有差异.

        Args:
            old_data: 库中机构字段。
            new_data: HTML 解析结果。

        Returns:
            存在任一字段差异时为 True。
        """
        for key in _COMPARE_FIELDS:
            old_val = (old_data.get(key) or "").strip() if isinstance(old_data.get(key), str) else ""
            new_val = (new_data.get(key) or "").strip()
            if old_val != new_val:
                return True
        return False

    @staticmethod
    def _date_only(dt_str: str) -> str:
        """取日期部分 YYYY-MM-DD.

        Args:
            dt_str: 日期时间字符串。

        Returns:
            日期部分；无效时返回空字符串。
        """
        if not dt_str or not isinstance(dt_str, str):
            return ""
        text = dt_str.strip()
        if len(text) >= 10:
            return text[:10]
        return text

    @staticmethod
    def _build_row(
        registration_number: str,
        file_path: str,
        source_time: str,
        compare_time: str,
        old_data: Dict[str, Any],
        new_data: Dict[str, str],
    ) -> Dict[str, Any]:
        """构造 cfdi_institution_changes 一行记录.

        Args:
            registration_number: 备案号。
            file_path: HTML 文件路径。
            source_time: 源数据日期（仅年月日）。
            compare_time: 比较日期（仅年月日）。
            old_data: 库中旧值。
            new_data: 解析新值。

        Returns:
            待 upsert 的变更行字典。
        """
        row: Dict[str, Any] = {
            "registration_number": registration_number,
            "original_path_file": file_path,
            "compare_path_file": file_path,
            "source_time": source_time,
            "compare_time": compare_time,
        }
        for key in _COMPARE_FIELDS:
            old_val = (old_data.get(key) or "").strip() if isinstance(old_data.get(key), str) else ""
            new_val = (new_data.get(key) or "").strip()
            if old_val == new_val:
                row[f"{key}_old"] = None
                row[f"{key}_new"] = None
            else:
                row[f"{key}_old"] = old_val
                row[f"{key}_new"] = new_val
        return row

    @staticmethod
    def _compare_files(cfg: ChangeConfig, logger: logging.Logger) -> Tuple[int, int]:
        """读取下载目录 HTML，与库中数据比对并写入变更表.

        Args:
            cfg: 含 download_dir、database_path 的配置。
            logger: 日志对象。

        Returns:
            (写入条数, 失败数)。
        """
        download_dir = Path(cfg.download_dir)
        html_files = [f for f in download_dir.glob("*.html") if f.is_file()]
        if not html_files:
            logger.info("  下载目录下无 HTML 文件: %s", download_dir)
            return 0, 0

        logger.info("  待比较文件数: %d", len(html_files))

        written = 0
        errors = 0
        compare_time = datetime.now().strftime("%Y-%m-%d")
        pbar = create_tqdm(
            total=len(html_files),
            desc="  处理文件",
            unit="个",
            ncols=120,
            leave=True,
            position=0,
        )

        try:
            with session_scope(cfg.database_path) as session:
                inst_repo = CFDIInstitutionsRepository(session)
                change_repo = CFDIInstitutionChangesRepository(session)
                for f in html_files:
                    try:
                        registration_number = f.stem
                        try:
                            html = get_file_content(str(f), encoding="utf-8")
                            new_data = parse_from_html(html, registration_number)
                        except (ValueError, OSError) as exc:
                            errors += 1
                            logger.debug("  解析失败: %s, %s", f.name, exc)
                            continue

                        old_data = inst_repo.get_for_change_compare(registration_number)
                        if old_data is None:
                            logger.debug("  库中无备案号: %s，跳过", registration_number)
                            continue

                        if not ChangeWorker._has_diff(old_data, new_data):
                            continue

                        source_time = ChangeWorker._date_only(old_data.get("updated_at") or "")
                        if not source_time:
                            source_time = compare_time

                        row = ChangeWorker._build_row(
                            registration_number,
                            str(f),
                            source_time,
                            compare_time,
                            old_data,
                            new_data,
                        )
                        change_repo.upsert(row)
                        written += 1
                    finally:
                        pbar.update(1)
        except Exception as exc:
            logger.error("  数据库错误: %s", exc, exc_info=True)
            raise
        finally:
            pbar.close()

        return written, errors

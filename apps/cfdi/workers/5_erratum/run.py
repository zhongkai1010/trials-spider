"""CFDI 勘误 run 模块.

步骤1: 加载配置和初始化
步骤2: 检查是否可执行勘误
步骤3: 统计待处理 HTML 文件
步骤4: 执行勘误任务
步骤5: 汇总结果
"""

from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from common.file import get_file_content
from common.log import Logger
from common.tqdm import create_tqdm
from database import session_scope
from database.repositories.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config
from utils.page import get_registration_number_from_html


@dataclass
class ErratumConfig(DatabaseConfig):
    """[erratum] 勘误配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    max_download_count: int = 500
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""


class ErratumWorker(BaseWorker):
    """CFDI 勘误 Worker：按 HTML 内备案号重命名不一致的文件名."""

    SECTION: ClassVar[str] = "erratum"

    def load_config(self) -> Any:
        """加载 erratum、[cfdi]、[database] 配置.

        Returns:
            解析后的 ``ErratumConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "erratum"
        name = self.config.get(sec, "name", fallback="勘误")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_erratum.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        max_download_count = self.config.getint("cfdi", "max_download_count", fallback=500)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        status_file = self.config.get("cfdi", "status_file", fallback="")
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  下载目录: {}", download_dir)
        return ErratumConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            max_download_count=max_download_count,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行：加载配置 → 前置检查 → 统计文件 → 勘误 → 汇总.

        Returns:
            含 total、inserted、skipped、error 的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
        # endregion

        # region 步骤2: 检查是否可执行勘误
        with self.step(2, "检查是否可执行勘误（is_update=1 且 is_deleted=0 的数量须为 0）"):
            try:
                with session_scope(cfg.database_path) as session:
                    pending_count = CFDIInstitutionRepository(session).count_not_updated_not_deleted()
            except Exception as exc:
                raise DatabaseError(
                    "查询待更新机构数量失败",
                    context={"database_path": cfg.database_path},
                    cause=exc,
                ) from exc
            if pending_count > 0:
                self.logger.info(
                    "  cfdi_institution 中 is_update=1 且 is_deleted=0 的数量为 {}，大于 0，跳过本 worker",
                    pending_count,
                )
                return self.make_result(0, 0, 1, 0)
        # endregion

        # region 步骤3: 统计待处理 HTML 文件
        with self.step(3, "统计待处理 HTML 文件"):
            html_files = [f for f in Path(cfg.download_dir).glob("*.html") if f.is_file()]
            total_files = len(html_files)
            self.logger.info("  文件总数: {}", total_files)
            if total_files == 0:
                self.logger.warning("  目录下无 HTML 文件，跳过勘误")
                return self.make_result(0, 0, 1, 0)
        # endregion

        # region 步骤4: 执行勘误任务
        with self.step(4, "执行勘误任务"):
            with self.tqdm_console_guard():
                renamed, err = ErratumWorker._process_files(cfg, html_files, self.logger)
            self.logger.info("  勘误完成，重命名={}，失败={}", renamed, err)
        # endregion

        # region 步骤5: 汇总结果
        with self.step(5, "汇总结果", end_division=False):
            total = renamed + err
            self.logger.info("  重命名: {}，失败: {}，合计: {}", renamed, err, total)
        # endregion

        return self.make_result(total, renamed, 0, err)

    @staticmethod
    def _process_files(
        cfg: ErratumConfig,
        html_files: list[Path],
        logger: Logger,
    ) -> tuple[int, int]:
        """遍历 HTML 文件，按备案号重命名不一致的文件.

        Args:
            cfg: 含 download_dir 的勘误配置。
            html_files: 待处理的 HTML 路径列表。
            logger: 日志对象。

        Returns:
            (重命名数, 失败数)。
        """
        process_dir = Path(cfg.download_dir)
        temp_dir = process_dir / ".temp"
        temp_dir.mkdir(parents=True, exist_ok=True)

        renamed = 0
        errors = 0

        pbar = create_tqdm(
            total=len(html_files),
            desc="  处理文件",
            unit="个",
            ncols=120,
            leave=False,
            position=0,
        )
        try:
            for f in html_files:
                try:
                    html = get_file_content(str(f), encoding="utf-8")
                    reg_no = get_registration_number_from_html(html)
                    if not reg_no or f.stem == reg_no:
                        continue
                    temp_path = temp_dir / f"{reg_no}.html"
                    if temp_path.exists():
                        temp_path.unlink()
                    logger.info("  重命名文件: {} -> {}.html (备案号: {})", f.name, reg_no, reg_no)
                    shutil.move(str(f), str(temp_path))
                    renamed += 1
                except (OSError, ValueError) as exc:
                    errors += 1
                    logger.debug("  处理失败: {}, {}", f.name, exc)
                finally:
                    pbar.update(1)
        finally:
            pbar.close()

        for fp in temp_dir.glob("*.html"):
            dest = process_dir / fp.name
            try:
                if dest.exists():
                    dest.unlink()
                shutil.move(str(fp), str(dest))
            except (OSError, ValueError) as exc:
                errors += 1
                logger.debug("  剪切回原目录失败: {} -> {}, {}", fp, dest, exc)

        if temp_dir.exists():
            shutil.rmtree(temp_dir)

        return renamed, errors


if __name__ == "__main__":
    ErratumWorker.main()

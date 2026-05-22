"""CFDI 数据归档 run 模块.

步骤1: 加载配置和初始化
步骤2: 检查是否可执行
步骤3: 复制下载目录到 save_dir/all
步骤4: 压缩下载目录为 save_dir/YYYYMMDD.zip
步骤5: 重置 is_update 与 is_parsed
步骤6: 汇总结果
"""

from __future__ import annotations

import logging
import shutil
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, Dict

from common.base_worker import BaseWorker
from common.database import DatabaseConfig, load_database_config
from common.exceptions import DatabaseError, STEP_ABORT_EXCEPTIONS, ValidationError
from common.tqdm import create_tqdm
from databse.base import session_scope
from databse.repositories.cfdi_institutions import CFDIInstitutionsRepository


@dataclass
class ArchiveConfig(DatabaseConfig):
    """[archive] 数据归档配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    download_dir: str = ""
    save_dir: str = ""


class ArchiveWorker(BaseWorker):
    """数据归档 Worker：复制/压缩下载文件并重置机构状态。"""

    SECTION: ClassVar[str] = "archive"

    def load_config(self) -> Any:
        """加载 archive 与 [cfdi] 节点配置。

        Returns:
            解析后的 ``ArchiveConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        sec = "archive"
        name = self.config.get(sec, "name", fallback="数据归档")
        log_filename = self.config.get(sec, "log_filename", fallback="cfdi_archive.log")
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        download_dir = self.config.get("cfdi", "download_dir", fallback="")
        save_dir = self.config.get("cfdi", "save_dir", fallback="")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  保存目录: %s", save_dir)
        return ArchiveConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            download_dir=download_dir,
            save_dir=save_dir,
        )

    def execute(self) -> Dict[str, Any]:
        """执行数据归档全流程。

        Returns:
            标准结果 dict；步骤中止时返回空结果。
        """
        try:
            return self._execute_steps()
        except STEP_ABORT_EXCEPTIONS:
            return self.empty_result()

    def _execute_steps(self) -> Dict[str, Any]:
        """按步骤执行数据归档。"""
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()
            download_dir = Path(self.require_str(cfg.download_dir, "download_dir"))
            save_dir = Path(self.require_str(cfg.save_dir, "save_dir"))

        with self.step(2, "检查是否可执行（is_update=0 且 is_deleted=0 的数量须为 0）"):
            unupdated_count = self._count_unupdated_not_deleted(cfg)
            if unupdated_count != 0:
                self.logger.info(
                    "  cfdi_institutions 中 is_update=0 且 is_deleted=0 的数量为 %d，不为 0，跳过本 worker",
                    unupdated_count,
                )
                return self.make_result(0, 0, 1, 0)
            self.logger.info("  条件满足，继续执行")

        with self.step(3, "将下载目录复制到 save_dir/all"):
            files_copied = self._copy_to_all(download_dir, save_dir)

        with self.step(4, "将下载目录所有文件压缩为 save_dir/YYYYMMDD.zip"):
            files_zipped = self._zip_download_dir(download_dir, save_dir)

        with self.step(5, "重置所有记录的 is_update=0 和 is_parsed=0"):
            reset_count = self._reset_institution_flags(cfg)
            self.logger.info("  重置记录数: %d", reset_count)

        with self.step(6, "汇总结果", end_division=False):
            self.logger.info("  复制文件数: %d", files_copied)
            self.logger.info("  压缩文件数: %d", files_zipped)
            self.logger.info("  重置记录数: %d", reset_count)

        total = files_copied + files_zipped
        return self.make_result(total, files_copied, 0, 0)

    def _count_unupdated_not_deleted(self, cfg: ArchiveConfig) -> int:
        """统计未更新且未删除的机构数量。"""
        try:
            with session_scope(cfg.database_path) as session:
                return CFDIInstitutionsRepository(session).count_unupdated_not_deleted()
        except Exception as exc:
            raise DatabaseError(
                "查询机构更新状态失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _reset_institution_flags(self, cfg: ArchiveConfig) -> int:
        """重置全部未删除机构的 is_update 与 is_parsed。"""
        try:
            with session_scope(cfg.database_path) as session:
                return CFDIInstitutionsRepository(session).reset_all_institutions_is_update()
        except Exception as exc:
            raise DatabaseError(
                "重置机构状态失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _copy_to_all(self, download_dir: Path, save_dir: Path) -> int:
        """复制下载目录文件到 save_dir/all。

        Args:
            download_dir: 下载目录。
            save_dir: 保存根目录。

        Returns:
            成功复制的文件数。
        """
        files_copied = 0
        if not download_dir.is_dir():
            self.logger.warning("  下载目录不存在或不是目录: %s", download_dir)
            return 0

        file_list = [f for f in download_dir.iterdir() if f.is_file()]
        all_dir = save_dir / "all"
        all_dir.mkdir(parents=True, exist_ok=True)
        with self.tqdm_console_guard():
            pbar = create_tqdm(
                total=len(file_list),
                desc="  复制到 save_dir/all",
                unit="个",
                ncols=120,
                leave=True,
                position=0,
            )
            try:
                for file_path in file_list:
                    try:
                        shutil.copy2(str(file_path), str(all_dir / file_path.name))
                        files_copied += 1
                    except OSError as exc:
                        self.logger.error("  复制文件失败: %s, error=%s", file_path.name, exc)
                    pbar.update(1)
            finally:
                pbar.close()
        self.logger.info("  复制文件数: %d -> %s", files_copied, all_dir)
        return files_copied

    def _zip_download_dir(self, download_dir: Path, save_dir: Path) -> int:
        """压缩下载目录并清空原目录。

        Args:
            download_dir: 下载目录。
            save_dir: 保存根目录。

        Returns:
            写入 zip 的文件数。
        """
        files_zipped = 0
        if not download_dir.is_dir():
            self.logger.warning("  下载目录不存在或不是目录: %s", download_dir)
            return 0

        zip_path = save_dir / f"{datetime.now().strftime('%Y%m%d')}.zip"
        zip_file_list = [f for f in download_dir.iterdir() if f.is_file()]
        try:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                with self.tqdm_console_guard():
                    pbar = create_tqdm(
                        total=len(zip_file_list),
                        desc="  打包 zip",
                        unit="个",
                        ncols=120,
                        leave=True,
                        position=0,
                    )
                    try:
                        for file_path in zip_file_list:
                            zf.write(file_path, file_path.name)
                            files_zipped += 1
                            pbar.update(1)
                    finally:
                        pbar.close()
            self.logger.info("  压缩文件数: %d -> %s", files_zipped, zip_path)

            for file_path in download_dir.iterdir():
                if not file_path.is_file():
                    continue
                try:
                    file_path.unlink()
                except OSError as exc:
                    self.logger.error("  清空下载目录时删除失败: %s, error=%s", file_path.name, exc)
            self.logger.info("  已清空下载目录: %s", download_dir)
        except OSError as exc:
            raise ValidationError(
                "压缩下载目录失败",
                context={"zip_path": str(zip_path)},
                cause=exc,
            ) from exc
        return files_zipped

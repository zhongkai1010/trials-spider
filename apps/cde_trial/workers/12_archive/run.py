"""数据归档 run 模块。

步骤1: 加载配置和初始化
步骤2: 重置解析状态
步骤3: 检查更新状态
步骤4: 将 HTML 复制到 save_dir/all
步骤5: 确定归档日期并确保 save_dir 存在
步骤6: 调用第三方工具打包 zip 并清空下载目录
步骤7: 结果汇总和统计
"""

from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from apps.cde_trial.constants import CDE_CONFIG_SECTION, LAST_UPDATED_COUNT_KEY
from apps.cde_trial.utils.archive_zip import (
    ZipBackend,
    ZipCompression,
    default_zip_threads,
    describe_zip_backend,
    find_7z_executable,
    normalize_zip_backend,
    normalize_zip_compression,
    pack_files_to_zip,
    remove_files_parallel,
)
from apps.cde_trial.utils.file import stem_to_reg_no
from common.base_worker import BaseWorker
from common.file import read_status_value
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class ArchiveConfig(DatabaseConfig):
    """[archive] 数据归档配置。"""

    name: str = ""
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""
    zip_compression: ZipCompression = "stored"
    zip_backend: ZipBackend = "auto"
    seven_zip_path: str = ""
    zip_threads: int = 0
    zip_delete_workers: int = 8


class ArchiveWorker(BaseWorker):
    """数据归档 Worker：重置解析状态，将下载目录 HTML 复制到 all 目录并打包 zip。"""

    SECTION: ClassVar[str] = "archive"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="数据归档")
        download_dir = self.config.get(CDE_CONFIG_SECTION, "download_dir", fallback="")
        save_dir = self.config.get(CDE_CONFIG_SECTION, "save_dir", fallback="")
        status_file = self.config.get(CDE_CONFIG_SECTION, "status_file", fallback="status.json")
        zip_compression = normalize_zip_compression(
            self.config.get(self.section, "zip_compression", fallback="stored"),
        )
        zip_backend = normalize_zip_backend(self.config.get(self.section, "zip_backend", fallback="auto"))
        seven_zip_path = self.config.get(self.section, "seven_zip_path", fallback="").strip()
        seven_zip_exe = find_7z_executable(seven_zip_path)
        zip_threads = default_zip_threads(self.config.getint(self.section, "zip_threads", fallback=0))
        zip_delete_workers = self.config.getint(self.section, "zip_delete_workers", fallback=8)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  下载目录: {}", download_dir)
            self.logger.info("  归档目录: {}", save_dir)
            self.logger.info("  状态文件: {}", status_file)
            self.logger.info("  zip 压缩模式: {}", zip_compression)
            self.logger.info(
                "  zip 打包后端: {}（配置={}，线程数={}）",
                describe_zip_backend(zip_backend, seven_zip_exe),
                zip_backend,
                zip_threads,
            )
            self.logger.info("  打包后并行删除线程数: {}", max(1, zip_delete_workers))
        return ArchiveConfig(
            **asdict(db_cfg),
            name=name,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
            zip_compression=zip_compression,
            zip_backend=zip_backend,
            seven_zip_path=seven_zip_path,
            zip_threads=zip_threads,
            zip_delete_workers=max(1, zip_delete_workers),
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: ArchiveConfig = self.load_config_safe()
            download_path = Path(cfg.download_dir)
            save_dir_path = Path(cfg.save_dir)

        with self.step(2, "重置解析状态"):
            init_db(cfg)
            try:
                with get_session_local()() as session:
                    reset_count = CDETrialRepository(session).reset_all_is_parsed()
                self.logger.info("  重置解析状态完成，重置记录数={}", reset_count)
            except Exception as e:
                self.logger.exception("  重置解析状态失败: {}", e)
                return self.make_result(0, 0, 0, 1)

        with self.step(3, "检查更新状态"):
            update_status_file = download_path / cfg.status_file
            last_updated_count = read_status_value(
                update_status_file,
                LAST_UPDATED_COUNT_KEY,
                self.logger,
                "最后更新的记录个数",
            )
            if last_updated_count is None or last_updated_count != 0:
                if last_updated_count is None:
                    self.logger.info("  更新状态文件不存在或为空，跳过归档")
                else:
                    self.logger.info("  最后更新的个数 = {}（不等于 0），跳过归档", last_updated_count)
                return self.make_result(0, 0, 1, 0)  # 仅当所有文件已处理后才能归档
            self.logger.info("  最后更新的个数 = 0，所有文件已处理，开始执行归档")

        with self.step(4, "将下载目录下所有 HTML 复制到 save_dir/all"):
            all_dir = save_dir_path / "all"
            copy_count = 0
            copy_error_count = 0
            try:
                all_dir.mkdir(parents=True, exist_ok=True)
                html_files = [p for p in download_path.iterdir() if p.is_file() and p.suffix.lower() == ".html"]
                with self.tqdm_console_guard():
                    pbar = create_tqdm(
                        total=len(html_files),
                        desc="步骤4 复制HTML到all",
                        unit="个",
                        leave=False,
                        position=0,
                    )
                    try:
                        for file_path in html_files:
                            reg_no = stem_to_reg_no(file_path.stem)
                            dest_file = all_dir / f"{reg_no}.html"
                            try:
                                shutil.copy2(file_path, dest_file)
                                copy_count += 1
                            except OSError as e:
                                copy_error_count += 1
                                self.logger.exception("  复制失败: {} -> {}, 错误: {}", file_path.name, dest_file.name, e)
                            finally:
                                pbar.update(1)
                    finally:
                        pbar.close()
                self.logger.info("  复制完成: {}，成功={}，失败={}", all_dir, copy_count, copy_error_count)
            except OSError as e:
                self.logger.exception("  创建 all 目录或复制失败: {}", e)
                return self.make_result(0, 0, 0, 1)

        with self.step(5, "确定归档日期并确保 save_dir 存在"):
            date_str = datetime.now().strftime("%Y%m%d")
            try:
                save_dir_path.mkdir(parents=True, exist_ok=True)
                self.logger.info("  归档日期: {}，归档目录: {}", date_str, save_dir_path)
            except OSError as e:
                self.logger.exception("  创建归档目录失败: {}", e)
                return self.make_result(0, 0, 0, 1)

        with self.step(6, "调用第三方工具打包下载目录为 zip"):
            zip_name = f"{date_str}.zip"
            zip_path = save_dir_path / zip_name
            archived_count = 0
            error_count = 0
            try:
                file_list = [p for p in download_path.iterdir() if p.is_file()]
                if not file_list:
                    self.logger.info("  下载目录下无文件，跳过打包")
                else:
                    seven_zip_exe = find_7z_executable(cfg.seven_zip_path)
                    backend_desc = describe_zip_backend(cfg.zip_backend, seven_zip_exe)
                    self.logger.info("  待打包文件数: {}", len(file_list))
                    self.logger.info("  打包目标: {}", zip_path)
                    self.logger.info(
                        "  打包方式: {}，压缩模式: {}，线程数: {}",
                        backend_desc,
                        cfg.zip_compression,
                        cfg.zip_threads,
                    )
                    if seven_zip_exe is not None and cfg.zip_backend != "zipfile":
                        self.logger.info(
                            "  已调用 7-Zip 外部进程批量打包，请等待完成（无逐文件进度）"
                        )
                    else:
                        self.logger.info(
                            "  使用标准库 zipfile 逐文件写入（无逐文件进度条）"
                        )
                    archived_count, error_count, success_paths = pack_files_to_zip(
                        zip_path,
                        file_list,
                        zip_compression=cfg.zip_compression,
                        zip_backend=cfg.zip_backend,
                        seven_zip_path=cfg.seven_zip_path,
                        zip_threads=cfg.zip_threads,
                        on_pack_error=lambda path, err: self.logger.exception(
                            "  打包失败: {}, 错误: {}",
                            path.name,
                            err,
                        ),
                    )
                    self.logger.info(
                        "  外部打包结束: {}，成功={}，失败={}",
                        zip_path.name,
                        archived_count,
                        error_count,
                    )
                    deleted = remove_files_parallel(
                        success_paths,
                        cfg.zip_delete_workers,
                        self.logger,
                    )
                    if deleted:
                        self.logger.info("  已删除下载目录中已打包的 {} 个文件", deleted)
            except OSError as e:
                self.logger.exception("  创建或写入 zip 失败: {}", e)
                error_count += 1

        with self.step(7, "结果汇总和统计", end_division=False):
            self.logger.info("  复制到 all 目录: {}，失败: {}", copy_count, copy_error_count)
            self.logger.info("  归档文件数: {}", archived_count)
            self.logger.info("  重置记录数: {}", reset_count)
            self.logger.info("  归档失败数: {}", error_count)

        return self.make_result(archived_count, archived_count, 0, error_count)


if __name__ == "__main__":
    ArchiveWorker.main()

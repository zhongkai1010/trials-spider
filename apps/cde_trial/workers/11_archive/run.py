"""数据归档 run 模块。

步骤1: 加载配置和初始化
步骤2: 重置解析状态
步骤3: 检查更新状态
步骤4: 将 HTML 复制到 save_dir/all
步骤5: 确定归档日期并确保 save_dir 存在
步骤6: 打包为 zip 并清空下载目录
步骤7: 结果汇总和统计
"""

from __future__ import annotations

import shutil
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar, Dict

from apps.cde_trial.constants import LAST_UPDATED_COUNT_KEY
from apps.cde_trial.utils.file import stem_to_reg_no
from common.base_worker import BaseWorker
from common.browser import BrowserConfig, load_browser_config
from common.config import DatabaseConfig, load_database_config
from common.file import read_status_value
from common.tqdm import create_tqdm
from databse.base import get_session_local, init_db


@dataclass
class ArchiveConfig(BrowserConfig, DatabaseConfig):
    """[archive] 数据归档配置。"""

    name: str = ""
    download_dir: str = ""
    save_dir: str = ""
    status_file: str = ""


class ArchiveWorker(BaseWorker):
    """数据归档 Worker：重置解析状态，将下载目录 HTML 复制到 all 目录并打包 zip。"""

    SECTION: ClassVar[str] = "archive"

    def load_config(self) -> Any:
        db_cfg = load_database_config(self.config, self.logger)
        browser_cfg = load_browser_config(self.config, self.logger)
        sec = "archive"
        name = self.config.get(sec, "name", fallback="数据归档")
        download_dir = self.config.get(sec, "download_dir", fallback="D:/projects/trials-spider/data/cde")
        save_dir = self.config.get(sec, "save_dir", fallback="D:/药物临床试验登记与信息公示平台")
        status_file = self.config.get(sec, "status_file", fallback="status.json")
        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  下载目录: %s", download_dir)
            self.logger.info("  归档目录: %s", save_dir)
            self.logger.info("  状态文件: %s", status_file)
        return ArchiveConfig(
            **asdict(db_cfg),
            **asdict(browser_cfg),
            name=name,
            download_dir=download_dir,
            save_dir=save_dir,
            status_file=status_file,
        )

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: ArchiveConfig = self.load_config_safe()
            download_path = Path(cfg.download_dir)
            save_dir_path = Path(cfg.save_dir)

        with self.step(2, "重置解析状态"):
            init_db(db_path=cfg.database_path)
            try:
                with get_session_local()() as session:
                    from sqlalchemy import text, update

                    from databse.repositories.cde_trials import CDETrialsRepository

                    session.execute(update(CDETrialsRepository.model).values(is_parsed=0))
                    session.commit()
                    reset_count = session.execute(text("SELECT changes()")).fetchone()[0]
                self.logger.info("  重置解析状态完成，重置记录数=%d", reset_count)
            except Exception as e:
                self.logger.error("  重置解析状态失败: %s", e, exc_info=True)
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
                    self.logger.info("  最后更新的个数 = %d（不等于 0），跳过归档", last_updated_count)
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
                        leave=True,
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
                                self.logger.error(
                                    "  复制失败: %s -> %s, 错误: %s",
                                    file_path.name,
                                    dest_file.name,
                                    e,
                                    exc_info=True,
                                )
                            finally:
                                pbar.update(1)
                    finally:
                        pbar.close()
                self.logger.info("  复制完成: %s，成功=%d，失败=%d", all_dir, copy_count, copy_error_count)
            except OSError as e:
                self.logger.error("  创建 all 目录或复制失败: %s", e, exc_info=True)
                return self.make_result(0, 0, 0, 1)

        with self.step(5, "确定归档日期并确保 save_dir 存在"):
            date_str = datetime.now().strftime("%Y%m%d")
            try:
                save_dir_path.mkdir(parents=True, exist_ok=True)
                self.logger.info("  归档日期: %s，归档目录: %s", date_str, save_dir_path)
            except OSError as e:
                self.logger.error("  创建归档目录失败: %s", e, exc_info=True)
                return self.make_result(0, 0, 0, 1)

        with self.step(6, "将下载目录下所有文件打包为 zip 放到 save_dir"):
            zip_name = f"{date_str}.zip"
            zip_path = save_dir_path / zip_name
            archived_count = 0
            error_count = 0
            try:
                file_list = [p for p in download_path.iterdir() if p.is_file()]
                if not file_list:
                    self.logger.info("  下载目录下无文件，跳过打包")
                else:
                    success_paths: list = []
                    with self.tqdm_console_guard():
                        pbar = create_tqdm(
                            total=len(file_list),
                            desc="步骤6 打包zip",
                            unit="个",
                            leave=True,
                            position=0,
                        )
                        try:
                            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                                for file_path in file_list:
                                    try:
                                        zf.write(file_path, arcname=file_path.name)
                                        archived_count += 1
                                        success_paths.append(file_path)
                                    except OSError as e:
                                        error_count += 1
                                        self.logger.error(
                                            "  打包失败: %s, 错误: %s",
                                            file_path.name,
                                            e,
                                            exc_info=True,
                                        )
                                    finally:
                                        pbar.update(1)
                        finally:
                            pbar.close()
                    self.logger.info("  打包完成: %s，成功=%d，失败=%d", zip_path, archived_count, error_count)
                    for file_path in success_paths:
                        try:
                            file_path.unlink()  # 打包成功后删除源文件
                        except OSError as e:
                            self.logger.warning("  删除已打包文件失败: %s, %s", file_path.name, e)
                    if success_paths:
                        self.logger.info("  已删除下载目录中已打包的 %d 个文件", len(success_paths))
            except OSError as e:
                self.logger.error("  创建或写入 zip 失败: %s", e, exc_info=True)
                error_count += 1

        with self.step(7, "结果汇总和统计", end_division=False):
            self.logger.info("  复制到 all 目录: %d，失败: %d", copy_count, copy_error_count)
            self.logger.info("  归档文件数: %d", archived_count)
            self.logger.info("  重置记录数: %d", reset_count)
            self.logger.info("  归档失败数: %d", error_count)

        return self.make_result(archived_count, archived_count, 0, error_count)

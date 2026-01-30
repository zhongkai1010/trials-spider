"""CFDI 数据归档 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 检查未更新记录数
3. 创建日期子文件夹
4. 迁移文件
5. 重置所有记录的 is_update=0 和 is_parsed=0
6. 结果汇总和统计
"""

import logging
import shutil
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import SQLiteClient, database_config_from_config
from common.worker import worker_run
from database.institution import (
    get_cfdi_institutions_unupdated_count,
    reset_all_institutions_is_update,
)
from utils.config import load_archive_config


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 数据归档主流程。数据库可由 main 中 run_with_database 预先初始化。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    archive_config = load_archive_config(config, config_path, logger)
    database_config = database_config_from_config(config)
    download_path = archive_config.download_path
    compare_path = archive_config.compare_path

    if not download_path or not str(download_path).strip():
        logger.error("  [archive] 下载文件目录 download_path 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not compare_path or not str(compare_path).strip():
        logger.error("  [archive] 比较目录 compare_path 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)
    # endregion

    # region 步骤2: 检查未更新记录数
    logger.info("步骤2: 检查未更新记录数")

    db = SQLiteClient(database_config.database_path, database_config)

    try:
        unupdated_count = get_cfdi_institutions_unupdated_count(db)
        logger.info("  未更新记录数: %d", unupdated_count)

        if unupdated_count > 0:
            logger.info("  存在未更新记录，跳过归档")
            return {
                "ok": True,
                "total": 0,
                "inserted": 0,
                "skipped": 0,
                "error": 0,
            }
        logger.info("-" * 60)

        # 步骤3: 创建日期子文件夹
        logger.info("步骤3: 创建日期子文件夹")
        today = datetime.now().strftime("%Y%m%d")
        archive_dir = compare_path / today
        archive_dir.mkdir(parents=True, exist_ok=True)
        logger.info("  归档目录: %s", archive_dir)
        logger.info("-" * 60)

        # 步骤4: 迁移文件
        logger.info("步骤4: 迁移文件")
        if not download_path.exists() or not download_path.is_dir():
            logger.warning("  下载文件目录不存在: %s", download_path)
            files_moved = 0
            files_deleted = 0
        else:
            html_files = list(download_path.glob("*.html"))
            html_files = [f for f in html_files if f.is_file()]
            files_moved = 0
            for html_file in html_files:
                try:
                    dest_file = archive_dir / html_file.name
                    if dest_file.exists():
                        logger.debug("  文件已存在，跳过: %s", html_file.name)
                        continue
                    shutil.move(str(html_file), str(dest_file))
                    files_moved += 1
                except Exception as e:
                    logger.error("  迁移文件失败: %s, error=%s", html_file.name, e)
            logger.info("  迁移文件数: %d", files_moved)

            # 删除目录下其他文件（非 HTML 文件）
            all_files = [f for f in download_path.iterdir() if f.is_file()]
            files_deleted = 0
            for file_path in all_files:
                try:
                    file_path.unlink()
                    files_deleted += 1
                except Exception as e:
                    logger.error("  删除文件失败: %s, error=%s", file_path.name, e)
            logger.info("  删除其他文件数: %d", files_deleted)
        logger.info("-" * 60)

        # 步骤6: 重置所有记录的 is_update=0 和 is_parsed=0
        logger.info("步骤6: 重置所有记录的 is_update=0 和 is_parsed=0")
        updated_count = reset_all_institutions_is_update(db)
        logger.info("  重置记录数: %d", updated_count)
        logger.info("-" * 60)

        # 步骤6: 结果汇总和统计
        logger.info("步骤6: 结果汇总和统计")
        logger.info("  迁移文件数: %d", files_moved)
        logger.info("  删除其他文件数: %d", files_deleted)
        logger.info("  重置记录数: %d", updated_count)

        return {
            "ok": True,
            "total": files_moved,
            "inserted": files_moved,
            "skipped": 0,
            "error": 0,
        }
    finally:
        db.close()


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 数据归档 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

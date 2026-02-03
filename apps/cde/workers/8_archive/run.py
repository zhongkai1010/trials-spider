"""CDE 数据归档 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 重置解析状态
3. 检查更新状态
4. 创建日期子文件夹
5. 将 download_path 下所有文件迁移到日期子目录（迁移后源目录清空）
6. 结果汇总和统计

该模块负责协调整个数据归档流程，包括配置加载、文件迁移和状态重置。
"""

import logging
import shutil
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from apps.cde.constants import LAST_UPDATED_COUNT_KEY
from common.database import SQLiteClient
from common.file import read_status_value
from common.worker import worker_run
from utils.config import load_archive_config


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 数据归档主流程

    执行流程：
    1. 加载配置和初始化
    2. 重置解析状态
    3. 检查更新状态
    4. 创建日期子文件夹
    5. 将 download_path 下所有文件迁移到日期子目录（迁移后源目录清空）
    6. 结果汇总和统计

    Args:
        section: 配置节点名称
        config: 配置对象
        logger: 日志对象

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        archive_config = load_archive_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤2: 重置解析状态

    logger.info("步骤2: 重置解析状态")

    db = SQLiteClient(archive_config.database_path, archive_config)
    reset_count = 0

    try:
        # 将所有记录的 is_parsed 设置为 0
        db.execute_and_commit("UPDATE cde_trials SET is_parsed = 0")
        reset_count = db.execute("SELECT changes()").fetchone()[0]
        logger.info("  重置解析状态完成，重置记录数=%d", reset_count)
    except Exception as e:
        logger.error("  重置解析状态失败: %s", e, exc_info=True)
        db.close()
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        db.close()

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 检查更新状态

    logger.info("步骤3: 检查更新状态")

    update_status_file = Path(archive_config.download_dir) / archive_config.status_file

    last_updated_count = read_status_value(
        update_status_file,
        LAST_UPDATED_COUNT_KEY,
        logger,
        "最后更新的记录个数",
    )

    if last_updated_count is None or last_updated_count != 0:
        if last_updated_count is None:
            logger.info("  更新状态文件不存在或为空，跳过归档")
        else:
            logger.info("  最后更新的个数 = %d（不等于 0），跳过归档", last_updated_count)
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 1,
            "error": 0,
        }

    logger.info("  最后更新的个数 = 0，所有文件已处理，开始执行归档")
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 创建日期子文件夹

    logger.info("步骤4: 创建日期子文件夹")

    date_str = datetime.now().strftime("%Y%m%d")
    date_subdir = Path(archive_config.save_dir) / date_str

    try:
        date_subdir.mkdir(parents=True, exist_ok=True)
        logger.info("  日期子文件夹创建成功: %s", date_subdir)
    except OSError as e:
        logger.error("  创建日期子文件夹失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 将 download_path 下所有文件迁移到日期子目录

    logger.info("步骤5: 将下载目录下所有文件迁移到归档日期子目录")

    archived_count = 0
    error_count = 0

    try:
        for file_path in Path(archive_config.download_dir).iterdir():
            if not file_path.is_file():
                continue
            dest_file = date_subdir / file_path.name
            try:
                if dest_file.exists():
                    logger.warning("  目标文件已存在，跳过: %s", dest_file.name)
                    continue
                shutil.move(str(file_path), str(dest_file))
                archived_count += 1
                logger.debug("  已迁移: %s -> %s", file_path.name, dest_file)
            except OSError as e:
                error_count += 1
                logger.error("  迁移失败: %s, 错误: %s", file_path.name, e, exc_info=True)
        logger.info("  迁移完成，成功=%d，失败=%d", archived_count, error_count)
    except OSError as e:
        logger.error("  遍历或迁移下载目录失败: %s", e, exc_info=True)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总和统计

    logger.info("步骤6: 结果汇总和统计")

    logger.info("  归档文件数: %d", archived_count)
    logger.info("  重置记录数: %d", reset_count)
    logger.info("  归档失败数: %d", error_count)

    # endregion

    return {
        "ok": error_count == 0,
        "total": archived_count,
        "inserted": archived_count,
        "skipped": 0,
        "error": error_count,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)

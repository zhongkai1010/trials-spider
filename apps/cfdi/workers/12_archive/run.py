"""CFDI 数据归档 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 检查未更新记录数
4. 创建日期子文件夹
5. 迁移文件
6. 重置所有记录的 is_update=0 和 is_parsed=0
7. 结果汇总和统计
"""

import logging
import shutil
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME
from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_cfdi_institutions_unupdated_count,
    reset_all_institutions_is_update,
)
from utils.config import initialize_database_if_needed, load_database_config


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据归档主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 检查未更新记录数
    4. 创建日期子文件夹
    5. 迁移文件
    6. 重置所有记录的 is_update=0 和 is_parsed=0
    7. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    database_config = load_database_config(config, config_path)
    database_path = database_config.get("database_path")
    use_wal_mode = database_config.get("use_wal_mode", True)

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 加载归档配置
    download_path_str = config.get("archive", "download_path", fallback="").strip()
    compare_path_str = config.get("archive", "compare_path", fallback="").strip()

    if not download_path_str:
        logger.error("  [archive] 下载文件目录 download_path 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not compare_path_str:
        logger.error("  [archive] 比较目录 compare_path 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    download_path = Path(download_path_str)
    if not download_path.is_absolute():
        download_path = (config_path.parent / download_path_str).resolve()
    else:
        download_path = download_path.resolve()

    compare_path = Path(compare_path_str)
    if not compare_path.is_absolute():
        compare_path = (config_path.parent / compare_path_str).resolve()
    else:
        compare_path = compare_path.resolve()

    logger.info("  数据库路径: %s", database_path)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  下载文件目录: %s", download_path)
    logger.info("  比较目录: %s", compare_path)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    database_path_resolved = initialize_database_if_needed(
        logger=logger,
        config=config,
        init_database=init_database,
        config_path=config_path,
    )

    if database_path_resolved is None:
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 检查未更新记录数
    logger.info("步骤3: 检查未更新记录数")

    # 创建数据库连接
    db_config = DatabaseConfig()
    db_config.use_wal_mode = use_wal_mode
    db_config.create_if_not_exists = False
    db_config.busy_timeout_ms = database_config.get("busy_timeout_ms", 30000)

    db = SQLiteClient(database_path, db_config)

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

        # 步骤4: 创建日期子文件夹
        logger.info("步骤4: 创建日期子文件夹")
        today = datetime.now().strftime("%Y%m%d")
        archive_dir = compare_path / today
        archive_dir.mkdir(parents=True, exist_ok=True)
        logger.info("  归档目录: %s", archive_dir)
        logger.info("-" * 60)

        # 步骤5: 迁移文件
        logger.info("步骤5: 迁移文件")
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

        # 步骤7: 结果汇总和统计
        logger.info("步骤7: 结果汇总和统计")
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


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据归档 run 入口函数

    协调整个数据归档流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行数据归档任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("archive", "name", fallback="数据归档")

    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result

"""CDE 数据归档 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 重置解析状态
4. 检查更新状态
5. 创建日期子文件夹
6. 迁移文件
7. 清理下载文件目录
8. 结果汇总和统计

该模块负责协调整个数据归档流程，包括配置加载、文件迁移和状态重置。
"""

import logging
import shutil
from configparser import ConfigParser
from datetime import datetime
from typing import Any, Dict

from constants import APP_NAME
from database.db import initialize_database_and_table

from common.sqlite import DatabaseConfig, SQLiteClient
from utils.config import load_archive_config, load_update_config
from utils.file import get_html_files
from utils.status import read_status_value


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据归档主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化
    3. 重置解析状态
    4. 检查更新状态
    5. 创建日期子文件夹
    6. 迁移文件
    7. 清理下载文件目录
    8. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    archive_cfg = load_archive_config(config)
    download_path = archive_cfg.get("download_path")
    compare_path = archive_cfg.get("compare_path")
    database_path = archive_cfg.get("database_path")
    create_if_not_exists = archive_cfg.get("create_if_not_exists", True)
    use_wal_mode = archive_cfg.get("use_wal_mode", True)

    # 需要读取 update 的 status_file 来检查更新状态
    update_cfg = load_update_config(config)
    update_status_file = update_cfg.get("status_file")

    # 验证配置
    if download_path is None or compare_path is None or database_path is None:
        logger.error("  下载文件目录、比较目录或数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if update_status_file is None:
        logger.error("  更新状态文件路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  下载文件目录: %s", download_path)
    logger.info("  比较目录: %s", compare_path)
    logger.info("  更新状态文件: %s", update_status_file)
    logger.info("  数据库路径: %s", database_path)
    logger.info("  数据库不存在时创建: %s", create_if_not_exists)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化
    logger.info("步骤2: 数据库初始化")

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
            busy_timeout_ms=archive_cfg.get("busy_timeout_ms", 30000),
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 重置解析状态
    logger.info("步骤3: 重置解析状态")

    db_config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=archive_cfg.get("busy_timeout_ms", 30000),
    )
    db = SQLiteClient(database_path_str, db_config)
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

    # 步骤4: 检查更新状态
    logger.info("步骤4: 检查更新状态")

    # 检查 update_status.json 中的 last_updated_count
    last_updated_count = read_status_value(
        update_status_file,
        "last_updated_count",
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

    # 步骤5: 创建日期子文件夹
    logger.info("步骤5: 创建日期子文件夹")

    # 创建 YYYYMMDD 格式的日期子文件夹
    date_str = datetime.now().strftime("%Y%m%d")
    date_subdir = compare_path / date_str

    try:
        date_subdir.mkdir(parents=True, exist_ok=True)
        logger.info("  日期子文件夹创建成功: %s", date_subdir)
    except OSError as e:
        logger.error("  创建日期子文件夹失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤6: 迁移文件
    logger.info("步骤6: 迁移文件")

    # 获取下载文件目录中的所有 HTML 文件
    html_files_result = get_html_files(download_path)
    if html_files_result is None:
        logger.warning("  下载文件目录不存在或无法访问: %s", download_path)
        html_files = []
    else:
        html_files = list(html_files_result)

    archived_count = 0
    error_count = 0

    # 迁移 HTML 文件到日期子目录
    for html_file in html_files:
        try:
            dest_file = date_subdir / html_file.name
            if dest_file.exists():
                logger.warning("  目标文件已存在，跳过: %s", dest_file)
                continue
            shutil.copy2(html_file, dest_file)
            archived_count += 1
            logger.debug("  文件已迁移: %s -> %s", html_file.name, dest_file)
        except OSError as e:
            error_count += 1
            logger.error("  迁移文件失败: %s, 错误: %s", html_file.name, e, exc_info=True)

    logger.info("  HTML 文件迁移完成，成功=%d，失败=%d", archived_count, error_count)
    logger.info("-" * 60)

    # 步骤7: 清理下载文件目录
    logger.info("步骤7: 清理下载文件目录")

    deleted_count = 0
    try:
        all_files = list(download_path.iterdir())
        for file_path in all_files:
            if file_path.is_file():
                try:
                    file_path.unlink()
                    deleted_count += 1
                except OSError as e:
                    logger.warning("  删除文件失败: %s, 错误: %s", file_path.name, e)
        logger.info("  清理下载文件目录完成，删除文件数=%d", deleted_count)
    except OSError as e:
        logger.warning("  清理下载文件目录失败: %s", e)
        logger.error("  清理下载文件目录异常: %s", e, exc_info=True)

    logger.info("-" * 60)

    # 步骤8: 结果汇总和统计
    logger.info("步骤8: 结果汇总和统计")

    logger.info("  归档文件数: %d", archived_count)
    logger.info("  重置记录数: %d", reset_count)
    logger.info("  归档失败数: %d", error_count)

    return {
        "ok": error_count == 0,
        "total": archived_count,
        "inserted": archived_count,
        "skipped": 0,
        "error": error_count,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据归档 run 入口函数

    协调整个数据归档流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行数据归档任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("archive", "name", fallback="数据归档")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result

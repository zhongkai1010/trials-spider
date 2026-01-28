"""CDE 注销记录检测 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 获取数据库中的注册号
4. 获取最新版本文件列表
5. 检测注销记录
6. 结果汇总和统计

该模块负责协调整个注销记录检测流程，包括配置加载、数据比对和日志记录。
"""

import logging
import re
from configparser import ConfigParser
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Set

from constants import APP_NAME

from common.sqlite import DatabaseConfig, SQLiteClient
from database.db import initialize_database_and_table
from database.deletion_log import deletion_log_exists, insert_deletion_log
from database.trials import fetch_all_registration_numbers

from utils.config import load_unregister_config

_DATE_SUBDIR_PATTERN = re.compile(r"^\d{8}$")


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 注销记录检测主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化
    3. 获取数据库中的注册号
    4. 获取最新版本文件列表
    5. 检测注销记录
    6. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_unregister_config(config)
    compare_dir_str = cfg.get("compare_dir", "").strip()
    database_path = cfg.get("database_path")
    create_if_not_exists = cfg.get("create_if_not_exists", True)
    use_wal_mode = cfg.get("use_wal_mode", True)
    busy_timeout_ms = cfg.get("busy_timeout_ms", 30000)

    if not compare_dir_str:
        logger.error("  [unregister] 比较目录 compare_dir 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 解析 compare_dir 路径（支持相对路径和绝对路径）
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    compare_dir = Path(compare_dir_str)
    if not compare_dir.is_absolute():
        compare_dir = (config_path.parent / compare_dir_str).resolve()
    else:
        compare_dir = compare_dir.resolve()

    logger.info("  比较目录: %s", compare_dir)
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
            busy_timeout_ms=busy_timeout_ms,
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 获取数据库中的注册号
    logger.info("步骤3: 获取数据库中的注册号")

    db_config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )
    db_registration_numbers: Set[str] = set()
    try:
        with closing(SQLiteClient(str(database_path), db_config)) as db:
            registration_numbers_list = fetch_all_registration_numbers(db)
            db_registration_numbers = set(registration_numbers_list)
        logger.info("  数据库中的注册号总数: %d", len(db_registration_numbers))
    except Exception as e:
        logger.error("  获取数据库注册号失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤4: 获取最新版本文件列表
    logger.info("步骤4: 获取最新版本文件列表")

    if not compare_dir.is_dir():
        logger.error("  比较目录不存在或不是目录: %s", compare_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 扫描所有日期子目录
    subdirs = [
        d
        for d in compare_dir.iterdir()
        if d.is_dir() and _DATE_SUBDIR_PATTERN.match(d.name)
    ]
    subdirs.sort(key=lambda x: x.name, reverse=True)  # 降序排列，最新版本在前

    if not subdirs:
        logger.info("  未找到日期子目录，跳过检测")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 获取最新版本的子目录
    latest_subdir = subdirs[0]
    logger.info("  最新版本子目录: %s", latest_subdir.name)
    logger.info("  比较目录下的子目录（共 %d 个）:", len(subdirs))
    for subdir in subdirs[:5]:  # 只显示前5个
        logger.info("    - %s", subdir.name)
    if len(subdirs) > 5:
        logger.info("    ... (还有 %d 个)", len(subdirs) - 5)

    # 获取最新版本子目录中所有 .html 文件名（不含路径和扩展名）
    latest_file_stems: Set[str] = set()
    for html_file in latest_subdir.glob("*.html"):
        if html_file.is_file():
            latest_file_stems.add(html_file.stem)

    logger.info("  最新版本文件数: %d", len(latest_file_stems))
    logger.info("-" * 60)

    # 步骤5: 检测注销记录
    logger.info("步骤5: 检测注销记录")

    # 找出在数据库中但不在最新版本文件中的注册号
    unregistered_numbers = [
        reg_num
        for reg_num in db_registration_numbers
        if reg_num not in latest_file_stems
    ]

    logger.info("  检测到可能注销的注册号: %d 个", len(unregistered_numbers))

    # 写入注销记录
    collect_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inserted_count = 0
    skipped_count = 0
    error_count = 0

    try:
        with closing(SQLiteClient(str(database_path), db_config)) as db:
            for reg_num in unregistered_numbers:
                try:
                    # 检查是否已存在（避免重复插入）
                    if deletion_log_exists(db, reg_num):
                        skipped_count += 1
                        continue

                    # 插入注销记录
                    insert_deletion_log(db, reg_num, collect_time)
                    inserted_count += 1
                except Exception as e:
                    error_count += 1
                    logger.warning("  写入注销记录失败: %s, 错误: %s", reg_num, e)

        logger.info("  写入注销记录: %d 个", inserted_count)
        if skipped_count > 0:
            logger.info("  跳过已存在记录: %d 个", skipped_count)
        if error_count > 0:
            logger.warning("  写入失败: %d 个", error_count)
    except Exception as e:
        logger.error("  检测注销记录失败: %s", e, exc_info=True)
        return {"ok": False, "total": len(unregistered_numbers), "inserted": inserted_count, "skipped": skipped_count, "error": error_count}
    logger.info("-" * 60)

    # 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")
    logger.info("  检测总数: %d", len(db_registration_numbers))
    logger.info("  最新版本文件数: %d", len(latest_file_stems))
    logger.info("  可能注销的注册号: %d 个", len(unregistered_numbers))
    logger.info("  写入注销记录数: %d", inserted_count)
    logger.info("  跳过已存在记录数: %d", skipped_count)
    logger.info("  错误数: %d", error_count)

    return {
        "ok": error_count == 0,
        "total": len(db_registration_numbers),
        "inserted": inserted_count,
        "skipped": skipped_count,
        "error": error_count,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 注销记录检测 run 入口函数

    协调整个注销记录检测流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行注销记录检测任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("unregister", "name", fallback="注销记录检测")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result

"""CDE 注销记录检测 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 获取数据库中的注册号
3. 获取最新版本文件列表（文件名如 33454-33451-CTR20130009.html 仅取 CTR20130009 参与比对）
4. 检测注销记录
5. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Set

from apps.cde.constants import DATE_SUBDIR_PATTERN
from common.database import SQLiteClient
from common.worker import worker_run
from database.deletion_log import deletion_log_exists, insert_deletion_log
from database.trials import fetch_all_registration_numbers
from utils.config import load_unregister_config
from utils.file import stem_to_reg_no


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 注销记录检测主流程

    执行流程：
    1. 加载配置和初始化
    2. 获取数据库中的注册号
    3. 获取最新版本文件列表
    4. 检测注销记录
    5. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        unregister_config = load_unregister_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    save_dir_str = (unregister_config.save_dir or "").strip()
    database_path_str = (unregister_config.database_path or "").strip()

    if not save_dir_str:
        logger.error("  [cde] 比较目录 save_dir 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not database_path_str:
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    compare_dir = Path(save_dir_str)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取数据库中的注册号

    logger.info("步骤2: 获取数据库中的注册号")

    db_registration_numbers: Set[str] = set()
    try:
        with closing(SQLiteClient(database_path_str, unregister_config)) as db:
            registration_numbers_list = fetch_all_registration_numbers(db)
            db_registration_numbers = set(registration_numbers_list)
        logger.info("  数据库中的注册号总数: %d", len(db_registration_numbers))
    except Exception as e:
        logger.error("  获取数据库注册号失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取最新版本文件列表

    logger.info("步骤3: 获取最新版本文件列表")

    if not compare_dir.is_dir():
        logger.error("  比较目录不存在或不是目录: %s", compare_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    subdirs = [d for d in compare_dir.iterdir() if d.is_dir() and DATE_SUBDIR_PATTERN.match(d.name)]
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

    # 从最新子目录 .html 文件名提取注册号（如 33454-33451-CTR20130009 -> CTR20130009）
    latest_reg_nos: Set[str] = set()
    for html_file in latest_subdir.glob("*.html"):
        if html_file.is_file():
            latest_reg_nos.add(stem_to_reg_no(html_file.stem))

    logger.info("  最新版本文件数: %d", len(latest_reg_nos))
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 检测注销记录

    logger.info("步骤4: 检测注销记录")

    unregistered_numbers = [reg_num for reg_num in db_registration_numbers if reg_num not in latest_reg_nos]

    logger.info("  检测到可能注销的注册号: %d 个", len(unregistered_numbers))

    # 写入注销记录
    collect_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inserted_count = 0
    skipped_count = 0
    error_count = 0

    try:
        with closing(SQLiteClient(database_path_str, unregister_config)) as db:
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
        return {
            "ok": False,
            "total": len(unregistered_numbers),
            "inserted": inserted_count,
            "skipped": skipped_count,
            "error": error_count,
        }
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 结果汇总和统计

    logger.info("步骤5: 结果汇总和统计")

    logger.info("  检测总数: %d", len(db_registration_numbers))
    logger.info("  最新版本文件数: %d", len(latest_reg_nos))
    logger.info("  可能注销的注册号: %d 个", len(unregistered_numbers))
    logger.info("  写入注销记录数: %d", inserted_count)
    logger.info("  跳过已存在记录数: %d", skipped_count)
    logger.info("  错误数: %d", error_count)

    # endregion

    return {
        "ok": error_count == 0,
        "total": len(db_registration_numbers),
        "inserted": inserted_count,
        "skipped": skipped_count,
        "error": error_count,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)

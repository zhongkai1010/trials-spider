"""采集区划信息 run 模块.

职责:
1. 加载配置和初始化（检查/创建当日下载目录）
2. 获取一级数据: 请求 getList?maxLevel=1, 交 task 写入，并在 task 中落盘 0_全国_空_空.json
3. 按 level=1 交 task 批量异步请求二级并写入，请求级 JSON 在 task 中按约定命名落盘
4. 按 level=2 交 task 批量异步请求三级并写入，请求级 JSON 在 task 中按约定命名落盘
5. 按 level=3 交 task 批量异步请求四级并写入
6. 汇总结果
"""

import logging
from configparser import ConfigParser
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.http import get_request
from common.log import remove_console_handlers, restore_handlers_form_section
from common.worker import worker_run
from utils.config import load_dmfw_mca_config

from .task import ROOT_PATH, save_root_response, task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """采集区划信息主流程."""
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        dmfw_mca_config = load_dmfw_mca_config(config, logger)
        get_list_url = (dmfw_mca_config.get_list_url or "").strip()
        if not get_list_url:
            logger.error("  get_list_url 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        download_root_str = (dmfw_mca_config.download_dir or "").strip()
        if not download_root_str:
            logger.error("  download_dir 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
        download_root = Path(download_root_str).resolve()

        today_str = date.today().strftime("%Y%m%d")
        download_dir = download_root / today_str

        # 如果当天目录已存在, 认为已经跑过本任务, 直接跳过
        if download_dir.exists() and download_dir.is_dir():
            logger.info("  当日目录已存在: %s", download_dir)
            logger.info("  跳过本次采集任务")
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        # 不存在则创建当日目录, 后续步骤使用
        download_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取一级数据

    logger.info("步骤2: 获取一级数据, 请求 getList?maxLevel=1, 交 task 写入")
    inserted_total = 0
    error = 0
    try:
        body = get_request(
            get_list_url,
            logger,
            params={"maxLevel": 1},
            timeout=30.0,
            retry_count=3,
            request_delay=1.0,
        )
    except Exception as e:
        logger.error("  一级请求失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}
    data = body.get("data") if isinstance(body, dict) else None
    if not data:
        logger.warning("  响应无 data, 跳过")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    # 保存一级全国数据到 0_0_全国_空_空_空.json
    save_root_response(download_dir=download_dir, data=data, logger=logger)
    children = data.get("children") or []
    logger.info("  data.children 数量: %d", len(children))
    try:
        db = SQLiteClient(dmfw_mca_config.database_path, dmfw_mca_config)
        try:
            n = task(children=children, parent_path=ROOT_PATH, db=db)
            inserted_total += n
            if n:
                logger.info("  一级批量写入 %d 条", n)
        finally:
            db.close()
    except Exception as e:
        logger.error("  写入失败: %s", e, exc_info=True)
        error = 1
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取二级数据

    logger.info("步骤3: level=1 父级, task 批量异步请求二级并写入")
    try:
        db = SQLiteClient(dmfw_mca_config.database_path, dmfw_mca_config)
        try:
            remove_console_handlers(logger)
            try:
                n = task(
                    level=1,
                    get_list_url=get_list_url,
                    db=db,
                    logger=logger,
                    progress_desc="level=1 children",
                    batch_count=dmfw_mca_config.batch_count,
                    download_dir=download_dir,
                )
                inserted_total += n
            finally:
                restore_handlers_form_section(logger, config, section)
        finally:
            db.close()
    except Exception as e:
        logger.error("  步骤3 失败: %s", e, exc_info=True)
        error = 1
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 获取三级数据

    logger.info("步骤4: level=2 父级, task 批量异步请求三级并写入")
    try:
        db = SQLiteClient(dmfw_mca_config.database_path, dmfw_mca_config)
        try:
            remove_console_handlers(logger)
            try:
                n = task(
                    level=2,
                    get_list_url=get_list_url,
                    db=db,
                    logger=logger,
                    progress_desc="level=2 children",
                    batch_count=dmfw_mca_config.batch_count,
                    download_dir=download_dir,
                )
                inserted_total += n
            finally:
                restore_handlers_form_section(logger, config, section)
        finally:
            db.close()
    except Exception as e:
        logger.error("  步骤4 失败: %s", e, exc_info=True)
        error = 1
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 获取四级数据

    logger.info("步骤5: level=3 父级, task 批量异步请求四级并写入")
    try:
        db = SQLiteClient(dmfw_mca_config.database_path, dmfw_mca_config)
        try:
            remove_console_handlers(logger)
            try:
                n = task(
                    level=3,
                    get_list_url=get_list_url,
                    db=db,
                    logger=logger,
                    progress_desc="level=3 children",
                    batch_count=dmfw_mca_config.batch_count,
                    download_dir=download_dir,  # 新增：让四级请求也按一次请求一个文件落盘
                )
                inserted_total += n
            finally:
                restore_handlers_form_section(logger, config, section)
        finally:
            db.close()
    except Exception as e:
        logger.error("  步骤5 失败: %s", e, exc_info=True)
        error = 1
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  总写入条数: %d", inserted_total)
    logger.info("  成功: %d, 错误: %d", inserted_total, error)

    # endregion

    return {
        "ok": error == 0,
        "total": inserted_total,
        "inserted": inserted_total,
        "skipped": 0,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口, 供 worker_mian_run / worker_main 调用."""
    return worker_run(section, config, run_func=_run, logger=logger)

"""中文机构 API run 模块。"""

from __future__ import annotations

import json
import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.tqdm import create_tqdm
from common.worker import worker_run
from database.trials_institution_names import fetch_grouped_clean_names
from database.trials_standard_institutions import fetch_all_standard_institutions
from utils.aliases import build_standard_alias_index
from utils.cn_api import call_cn_api, create_cn_api_client
from utils.config import load_cn_api_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """中文机构 API 主流程（单线程）。"""
    log_config = load_log_config(config, section)

    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置和初始化")
    try:
        api_config = load_cn_api_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}
    logger.info("  数据库路径: %s", api_config.database_path)
    logger.info("  API URL: %s", api_config.api_url)
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 查询待处理 clean_name 分组
    logger.info("步骤2: 查询待处理 clean_name 分组")
    try:
        client = create_cn_api_client(api_key=api_config.api_key, api_url=api_config.api_url)
        db = SQLiteClient(api_config.database_path, api_config)
        rows = fetch_all_standard_institutions(db)
        standard_alias_index = build_standard_alias_index(rows if rows else [])
        grouped_rows = fetch_grouped_clean_names(db, category="cn_pure", is_manual=0, min_count=2)
    except Exception as e:
        logger.error("  初始化或查询失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "processed": 0, "matched": 0, "alias_updated": 0, "skipped": 0, "error": 1}
    total_rows = len(grouped_rows)
    logger.info("  需要处理的 clean_name 数量: %d", total_rows)
    logger.info("-" * 60)
    # endregion

    if total_rows <= 0:
        try:
            db.close()
        except Exception:
            pass
        return {"ok": True, "total": 0, "processed": 0, "matched": 0, "alias_updated": 0, "skipped": 0, "error": 0}

    remove_console_handlers(logger)
    # region 步骤3: 循环调用 API，并立即回写数据库
    logger.info("步骤3: 循环调用 API，并立即回写数据库")
    api_error = 0
    processed = 0
    matched = 0
    alias_updated = 0
    names_updated_rows = 0
    skipped = 0
    error = 0
    pbar_api = create_tqdm(
        total=len(grouped_rows),
        desc="中文机构 API-步骤3 调用接口并回写",
        unit="条",
        position=0,
        leave=True,
    )
    try:
        for row in grouped_rows:
            clean_name = str(row.get("clean_name") or "").strip()
            if not clean_name:
                pbar_api.update(1)
                continue
            try:
                logger.info("  API 请求参数: clean_name=%s", clean_name)
                api_data = call_cn_api(client, clean_name=clean_name)
                logger.info("  API 响应结果: %s", json.dumps(api_data, ensure_ascii=False))
                one = task(
                    db,
                    item={"clean_name": clean_name, "api_data": api_data},
                    standard_alias_index=standard_alias_index,
                )
                processed += int(one.get("processed", 0))
                matched += int(one.get("matched", 0))
                alias_updated += int(one.get("alias_updated", 0))
                names_updated_rows += int(one.get("names_updated_rows", 0))
                skipped += int(one.get("skipped", 0))
                error += int(one.get("error", 0))
            except Exception as e:
                api_error += 1
                logger.error("  API 调用失败 clean_name=%s, error=%s", clean_name, e, exc_info=True)
            finally:
                pbar_api.update(1)
    finally:
        try:
            pbar_api.close()
        except Exception:
            pass
    logger.info("  已处理条数: %d", processed)
    if api_error:
        logger.warning("  API 调用错误数: %d", api_error)
    logger.info("-" * 60)
    # endregion
    restore_handlers_from_config(logger, log_config)
    try:
        db.close()
    except Exception:
        pass

    # region 步骤4: 汇总结果
    logger.info("步骤4: 汇总结果")
    logger.info("  总处理条数: %d", total_rows)
    logger.info("  已处理 clean_name: %d", processed)
    logger.info("  匹配标准机构: %d", matched)
    logger.info("  标准别名更新次数: %d", alias_updated)
    logger.info("  names 受影响行数: %d", names_updated_rows)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误数: %d", error + api_error)
    logger.info("-" * 60)
    # endregion

    return {
        "ok": (error + api_error) == 0,
        "total": total_rows,
        "processed": processed,
        "matched": matched,
        "alias_updated": alias_updated,
        "names_updated_rows": names_updated_rows,
        "skipped": skipped,
        "error": error + api_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中文机构 API run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

"""生成 address.json 的 run 模块.

职责:
1. 加载配置和数据库连接
2. 全量查询 region_standard_flat 表数据
3. 将结果写入 address.json（路径由配置指定）
"""

from __future__ import annotations

import json
import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, Optional

from common.address import build_region_json_structure, region_json_to_dict
from common.database import SQLiteClient, load_database_config
from common.worker import worker_run
from database.region_standard_flat import get_all_region_standard_flat_rows
from utils.config import load_generate_config


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """生成 address.json 主流程。"""
    total = 0
    error = 0

    # region 步骤1: 加载配置和数据库

    logger.info("步骤1: 加载配置和初始化")
    try:
        generate_config = load_generate_config(config, logger)
        if not generate_config.enabled:
            logger.info("  generate 任务未启用(enabled = False)，直接跳过")
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        db_cfg = load_database_config(config, logger)
        db = SQLiteClient(db_cfg.database_path, db_cfg)
    except Exception as e:  # noqa: BLE001
        logger.error("  加载配置或初始化数据库失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    output_path_str = (generate_config.output_path or "").strip()
    if not output_path_str:
        logger.error("  output_path 未配置，无法生成 address.json")
        db.close()
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    output_path = Path(output_path_str)
    if not output_path.is_absolute():
        # 相对路径时，默认相对于 apps/region 目录
        output_path = Path(__file__).resolve().parent.parent / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("  address.json 输出路径: %s", output_path)
    logger.info("-" * 60)

    # endregion

    try:
        # region 步骤2: 查询 region_standard_flat 全量数据

        logger.info("步骤2: 查询 region_standard_flat 全量数据")
        try:
            rows = get_all_region_standard_flat_rows(db)
        except Exception as e:  # noqa: BLE001
            logger.error("  查询 region_standard_flat 失败: %s", e, exc_info=True)
            error = 1
            rows = []
        else:
            total = len(rows)
            logger.info("  region_standard_flat 记录数: %d", total)
        logger.info("-" * 60)

        # endregion

        # region 步骤3: 构建层级 JSON 结构并写文件

        region_data = build_region_json_structure(rows, total, logger)

        logger.info("步骤4: 写入 address.json")
        try:
            with output_path.open("w", encoding="utf-8") as f:
                # generated_at 由此处统一填充
                from datetime import datetime, timedelta, timezone

                tz_utc_8 = timezone(timedelta(hours=8))
                generated_at = datetime.now(tz=tz_utc_8).isoformat(timespec="seconds")
                json_dict: Dict[str, Any] = region_json_to_dict(region_data, generated_at)
                json.dump(json_dict, f, ensure_ascii=False, indent=2)
        except Exception as e:  # noqa: BLE001
            logger.error("  写入 address.json 失败: %s", e, exc_info=True)
            error = 1
        else:
            logger.info("  address.json 写入完成")
        logger.info("-" * 60)

        # endregion

    finally:
        db.close()

    return {
        "ok": error == 0,
        "total": total,
        "inserted": 0,
        "skipped": 0,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

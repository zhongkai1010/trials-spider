"""NMPA 补充申请公示 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取数据并写入数据库
步骤3: 汇总结果
"""

import logging
from configparser import ConfigParser
from contextlib import closing
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.worker import worker_run
from database.cde_review_supplement import upsert_cde_review_supplement_batch
from utils.config import load_review_supplement_config
from utils.page_review_supplement import scrape_review_supplement_list_batches


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """补充资料公示：单进程打开浏览器遍历筛选并写库。"""

    logger.info("步骤1: 加载配置和初始化")
    try:
        worker_config = load_review_supplement_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    target_url = (worker_config.target_url or "").strip()
    if not target_url:
        logger.warning("  target_url 未配置，跳过抓取")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    logger.info("步骤2: 获取数据并写入数据库")
    total_inserted = 0
    total_skipped = 0
    error_count = 0
    try:
        with closing(SQLiteClient(worker_config.database_path, worker_config)) as db:
            query_count = 0
            nonempty_write_count = 0
            for ctx, records in scrape_review_supplement_list_batches(
                browser_config=worker_config,
                target_url=target_url,
                logger=logger,
            ):
                query_count += 1
                if not records:
                    continue
                nonempty_write_count += 1
                ins, skp = upsert_cde_review_supplement_batch(
                    db,
                    records,
                    publicity_type=ctx["publicity_type"],
                    review_department=ctx["review_department"],
                    review_branch=ctx.get("review_branch", ""),
                    type_label=ctx["type_label"],
                )
                total_inserted += ins
                total_skipped += skp
            logger.info(
                "  本轮共完成 %d 次补充资料列表查询；其中 records 非空并已写库的 %d 次；"
                "records 为空的查询已跳过写库。",
                query_count,
                nonempty_write_count,
            )
    except Exception as e:
        logger.error("  步骤2 执行失败: %s", e, exc_info=True)
        error_count = 1

    logger.info("-" * 60)

    logger.info("步骤3: 汇总结果")
    total_processed = total_inserted + total_skipped
    logger.info(
        "  写入行: 新增 %d, 跳过(已存在) %d; 失败标记 %d",
        total_inserted,
        total_skipped,
        error_count,
    )
    logger.info("-" * 60)

    return {
        "ok": error_count == 0,
        "total": total_processed,
        "inserted": total_inserted,
        "skipped": total_skipped,
        "error": error_count,
    }


def run(section: str, config: ConfigParser, logger: Optional[logging.Logger] = None) -> Dict[str, Any]:
    """补充申请公示 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)

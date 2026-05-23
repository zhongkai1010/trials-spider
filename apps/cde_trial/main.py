"""
CDE 临床试验数据采集

执行流程：依次创建各 Worker 实例并执行。
"""

import os
import sys
from pathlib import Path

from apps.cde_trial.workers import (
    ArchiveWorker,
    CompareWorker,
    DrugWorker,
    ErratumWorker,
    EthicsWorker,
    InstitutionWorker,
    InvestigatorWorker,
    ParserWorker,
    ScraperWorker,
    SponsorWorker,
    StatisticsWorker,
    UnregisterWorker,
    UpdateWorker,
)
from common.config import load_config, load_database_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import get_logger_from_config, load_log_config, setup_logger_from_config
from databse.base import create_tables, init_db


def main():
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    log_config = load_log_config(config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务开始执行")
    logger.info("=" * 60)

    logger.info("  初始化数据库表结构")
    db_cfg = load_database_config(config, logger)
    init_db(db_path=db_cfg.database_path)
    create_tables()
    logger.info("  数据库表结构初始化完成")

    worker_classes = [
        ScraperWorker,
        UpdateWorker,
        ErratumWorker,
        CompareWorker,
        ParserWorker,
        InstitutionWorker,
        InvestigatorWorker,
        SponsorWorker,
        DrugWorker,
        EthicsWorker,
        StatisticsWorker,
        ArchiveWorker,
        UnregisterWorker,
    ]

    for worker_cls in worker_classes:
        section = worker_cls.SECTION
        name = config.get(section, "name", fallback=section)
        enabled = config.getboolean(section, "enabled", fallback=True)
        logger.info("")
        logger.info("-" * 60)
        logger.info("  [%s] %s", section, name)
        logger.info("-" * 60)
        if not enabled:
            logger.info("  [%s] 已禁用，跳过", section)
            continue
        worker_logger = get_logger_from_config(config, section)
        worker = worker_cls(config, worker_logger)
        result = worker.execute()
        ok = result.get("ok", False)
        inserted = result.get("inserted", 0)
        skipped = result.get("skipped", 0)
        total = result.get("total", 0)
        error = result.get("error", 0)
        logger.info(
            "  %s: %s — 新增 %d, 跳过 %d, 失败 %d",
            name,
            "成功" if ok else "部分失败",
            inserted,
            skipped,
            error,
        )
        if total > 0 and total != inserted + skipped + error:
            logger.info("    明细: 总 %d, 新增 %d, 跳过 %d, 错误 %d", total, inserted, skipped, error)

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

"""
地区数据采集

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一执行）。
1. country_code - 国家/区划代码
2. dmfw_mca - 采集区划信息（地名服务·民政）
3. xzqh_mca - 采集全国行政区划信息
4. classification - 行政区域数据归类
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from database.db import table_creators
from workers.classification import run as run_classification  # type: ignore
from workers.country_code import run as run_country_code  # type: ignore
from workers.dmfw_mca import run as run_dmfw_mca  # type: ignore
from workers.generate import run as run_generate  # type: ignore
from workers.xzqh_mca import run as run_xzqh_mca  # type: ignore


def main() -> None:
    """主函数：程序入口，依次调用 worker_mian_run 执行各 worker."""
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    log_config = load_log_config(config)
    logger = setup_logger_from_config(log_config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务开始执行")
    logger.info("=" * 60)

    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("country_code", run_country_code, True),
        ("dmfw_mca", run_dmfw_mca, True),
        ("xzqh_mca", run_xzqh_mca, True),
        ("classification", run_classification, True),
        ("generate", run_generate, True),
    ]

    for section, run_func, add_blank_lines in workers:
        worker_mian_run(
            section=section,
            run_func=run_func,
            logger=logger,
            config=config,
            add_blank_lines=add_blank_lines,
        )

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

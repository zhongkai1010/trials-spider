"""CTR 中国临床试验注册中心数据采集.

执行流程:
1. 读取配置文件并初始化日志系统
2. 初始化数据库表结构(由 run_with_database 统一处理)
3. 按顺序调用各 worker 执行任务
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from constants import APP_NAME
from database.db import create_ctr_trials_details_table, create_ctr_trials_table
from workers.download import run as run_download  # type: ignore
from workers.parser import run as run_parser  # type: ignore
from workers.scraper import run as run_scraper  # type: ignore


def main():
    """主函数: 程序入口, 负责初始化和调用运行逻辑."""
    config_path = Path(__file__).parent / "config.ini"

    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    log_config = load_log_config(config, name=APP_NAME, log_filename="ctr.log")
    logger = setup_logger_from_config(log_config)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)

    table_creators = [
        create_ctr_trials_table,
        create_ctr_trials_details_table,
    ]
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("scraper", run_scraper, True),
        ("download", run_download, True),
        ("parser", run_parser, True),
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
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

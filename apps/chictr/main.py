"""ChiCTR 临床试验数据采集主入口.

执行流程: 依次调用各 worker 的 run (由 common.worker.worker_mian_run 统一加载配置, 创建 logger, 执行任务).
1. scraper - 列表抓取, 写入 ctr_trials
2. download - 详情页下载
3. parser - 详情页解析, 写入 ctr_trials_details
4. institution - 机构信息提取
5. investigator - 研究者信息提取
6. archive - 文件归档
7. change_scraper - 历史版本列表解析, 写入 ctr_trials_changes
8. change_download - 历史版本详情下载
9. change_parser - 历史版本详情解析, 更新 ctr_trials_changes
10. status_check - 试验状态检查
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from database.db import (
    table_creators,
)
from workers.archive import run as run_archive  # type: ignore
from workers.change_download import run as run_change_download  # type: ignore
from workers.change_parser import run as run_change_parser  # type: ignore
from workers.change_scraper import run as run_change_scraper  # type: ignore
from workers.download import run as run_download  # type: ignore
from workers.institution import run as run_institution  # type: ignore
from workers.investigator import run as run_investigator  # type: ignore
from workers.parser import run as run_parser  # type: ignore
from workers.scraper import run as run_scraper  # type: ignore
from workers.status_check import run as run_status_check  # type: ignore


def main() -> None:
    """主函数: 程序入口, 依次调用 worker_mian_run 执行各 worker."""

    # 加载配置文件
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    # 获取日志配置
    log_config = load_log_config(config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info("%s 任务开始执行", app_name)
    logger.info("=" * 60)

    # 获取数据库配置

    # 初始化数据库表结构
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("scraper", run_scraper, True),
        ("download", run_download, True),
        ("parser", run_parser, True),
        ("institution", run_institution, True),
        ("investigator", run_investigator, True),
        ("archive", run_archive, True),
        ("change_scraper", run_change_scraper, True),
        ("change_download", run_change_download, True),
        ("change_parser", run_change_parser, True),
        ("status_check", run_status_check, False),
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
    logger.info("%s 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

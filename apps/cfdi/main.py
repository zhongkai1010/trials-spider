"""
CFDI 临床试验机构备案数据采集

执行流程：参考 apps/cde/main.py，依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一执行）。
1. scraper - 数据抓取
2. unregister - 注销记录检测
3. download - 数据下载
4. update - 数据更新
5. erratum - 勘误
6. change - 机构变更比较
7. parser - 数据解析
8. address - 地址解析
9. province - 省份补全
10. geocoder - 地理编码
11. investigator - 研究者数据同步
12. inspection - 监督检查数据同步
13. archive - 数据归档
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from database.db import table_creators
from workers.address import run as run_address  # type: ignore
from workers.archive import run as run_archive  # type: ignore
from workers.change import run as run_change  # type: ignore
from workers.download import run as run_download  # type: ignore
from workers.erratum import run as run_erratum  # type: ignore
from workers.geocoder import run as run_geocoder  # type: ignore
from workers.inspection import run as run_inspection  # type: ignore
from workers.investigator import run as run_investigator  # type: ignore
from workers.parser import run as run_parser  # type: ignore
from workers.province import run as run_province  # type: ignore
from workers.scraper import run as run_scraper  # type: ignore
from workers.unregister import run as run_unregister  # type: ignore
from workers.update import run as run_update  # type: ignore


def main():
    """主函数：程序入口，依次调用 worker_mian_run 执行各 worker。"""
    # 加载配置文件
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)
    APP_NAME = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="")

    # 获取日志配置并初始化
    log_config = load_log_config(config)
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)

    # 初始化数据库表结构
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info(" ")

    workers = [
        ("scraper", run_scraper, True),
        ("unregister", run_unregister, True),
        ("download", run_download, True),
        ("update", run_update, True),
        ("erratum", run_erratum, True),
        ("change", run_change, True),
        ("parser", run_parser, True),
        ("address", run_address, True),
        ("province", run_province, True),
        ("geocoder", run_geocoder, True),
        ("investigator", run_investigator, True),
        ("inspection", run_inspection, True),
        ("archive", run_archive, False),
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

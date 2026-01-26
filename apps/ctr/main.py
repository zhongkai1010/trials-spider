"""
CTR 中国临床试验注册中心数据采集

执行流程：
1. 读取配置文件并初始化日志系统
2. 调用 run 执行数据抓取任务（scraper）
3. 调用 run 执行数据解析任务（parser）
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.log import run_worker_task, setup_logger_from_config
from workers.download import run as run_download
from workers.parser import run as run_parser
from workers.scraper import run as run_scraper

from constants import APP_NAME


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
    config_path = Path(__file__).parent / "config.ini"

    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    logger = setup_logger_from_config(config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)

    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="scraper",
        run_func=run_scraper,
    )

    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="parser",
        run_func=run_parser,
    )

    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="download",
        run_func=run_download,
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

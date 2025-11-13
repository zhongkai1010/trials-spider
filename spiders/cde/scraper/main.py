import os
import sys
import configparser
from pathlib import Path
import logging

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from common.log import setup_logger_from_config
from constants import (
    CONFIG_MAIN_SECTION,
    CONFIG_FILE_NAME,
    CONFIG_ENABLED_KEY,
    CONFIG_LOG_SECTION,
    CONFIG_TASK_SECTION,
    CONFIG_BROWSER_SECTION,
)

from run import run as scraper_run
 

logger = logging.getLogger(__name__)


def main():
    name = "采集CDE临床试验数据"

    # 读取配置文件
    config_path = Path(__file__).parent / CONFIG_FILE_NAME
    config = configparser.ConfigParser(interpolation=None)
    config.read(config_path, encoding="utf-8")

    # fmt: off
    main_config = {
        "log": {
            "enabled": config.getboolean(CONFIG_LOG_SECTION, CONFIG_ENABLED_KEY, fallback=True),
            "level": config.get(CONFIG_LOG_SECTION, "level", fallback="INFO"),
            "log_dir": config.get(CONFIG_LOG_SECTION, "log_dir", fallback=""),
            "log_filename": config.get(CONFIG_LOG_SECTION, "log_filename", fallback="scraper.log"),
            "console": config.getboolean(CONFIG_LOG_SECTION, "console", fallback=True),
            "file": config.getboolean(CONFIG_LOG_SECTION, "file", fallback=True),
            "encoding": config.get(CONFIG_LOG_SECTION, "encoding", fallback="utf-8"),
        },
        "task": {
            "max_workers": config.getint(CONFIG_TASK_SECTION, "max_workers", fallback=10),
            "start_page": config.getint(CONFIG_TASK_SECTION, "start_page", fallback=1),
            "end_page": config.getint(CONFIG_TASK_SECTION, "end_page", fallback=1000),
        },
        "browser": {
            "headless": config.getboolean(CONFIG_BROWSER_SECTION, "headless", fallback=True),
            "slow_mo": config.getint(CONFIG_BROWSER_SECTION, "slow_mo", fallback=500),
            "page_timeout": config.getint(CONFIG_BROWSER_SECTION, "page_timeout", fallback=60),
        },
    }
    # fmt: on

    logger = setup_logger_from_config(
        main_config, __name__, default_log_filename="scraper.log"
    )
    logger.info("=" * 60)
    logger.info(f"{name} 任务开始执行")
    logger.info("=" * 60)

    # 读取主配置
    enabled = config.getboolean(CONFIG_MAIN_SECTION, CONFIG_ENABLED_KEY, fallback=True)
    if not enabled:
        logger.warning(f"{name} 任务已禁用，跳过执行")
        return

    scraper_run(main_config)

    logger.info("=" * 60)
    logger.info(f"{name} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()

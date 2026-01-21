"""CDE 数据抓取 worker 单独运行入口

单独执行时：加载 config.ini、初始化日志、调用 worker_scraper，并处理 KeyboardInterrupt。

单独运行方式（需在 apps/cde 下执行）：
  python -m workers.scraper
  python -m workers.scraper.main
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.log import setup_logger_from_config

from constants import APP_NAME

from .run import run


def main() -> None:
    """单独运行：加载配置、初始化日志、调用 run。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        sys.exit(1)
    logger = setup_logger_from_config(config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} worker_scraper 单独运行")
    logger.info("=" * 60)
    try:
        result = run(logger, config)
        logger.info(
            "抓取结果: 状态=%s, 总数=%d, 成功=%d, 跳过=%d, 失败=%d",
            "成功" if result.get("ok") else "异常",
            result.get("total", 0),
            result.get("inserted", 0),
            result.get("skipped", 0),
            result.get("error", 0),
        )
        logger.info("=" * 60)
        logger.info(f"{APP_NAME} worker_scraper 结束")
        logger.info("=" * 60)
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)


if __name__ == "__main__":
    main()

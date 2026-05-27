"""试验用药品名称清理与标准化。

TODO: 后续补充具体 Worker 逻辑。
"""

import os
import sys
from pathlib import Path

import databse.models  # noqa: F401
from common.config import load_config, load_database_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import get_logger_from_config, load_log_config, setup_logger_from_config
from databse.base import create_tables, init_db


def main() -> None:
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    log_config = load_log_config(config)
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info("%s 任务开始执行", app_name)
    logger.info("=" * 60)

    db_cfg = load_database_config(config, logger)
    logger.info("  初始化数据库表结构")
    init_db(db_path=db_cfg.database_path)
    create_tables()
    logger.info("  数据库表结构初始化完成")

    # TODO: 后续补充 Worker 执行逻辑

    logger.info("=" * 60)
    logger.info("%s 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

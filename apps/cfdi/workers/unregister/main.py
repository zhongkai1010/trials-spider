"""CFDI 注销记录检测 worker 入口

提供命令行入口，用于单独运行注销记录检测任务。
"""

import sys
from pathlib import Path

from common.config import load_config
from common.log import setup_logger_from_config
from constants import APP_NAME
from database.db import initialize_database_and_table

from .run import run


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
    # 步骤1: 读取配置文件并初始化日志系统
    config_path = Path(__file__).parent.parent.parent / "config.ini"

    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    # 从 worker 配置节点读取 log_filename（如果存在）
    worker_log_filename = config.get("unregister", "log_filename", fallback=None)
    if worker_log_filename:
        worker_log_filename = worker_log_filename.strip()
        if not worker_log_filename:
            worker_log_filename = None

    logger = setup_logger_from_config(config, APP_NAME, log_filename_override=worker_log_filename)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 注销记录检测任务开始执行")
    logger.info("=" * 60)

    # 步骤1.5: 初始化数据库
    database_path_str = config.get("database", "database_path", fallback="").strip()
    if database_path_str:
        create_if_not_exists = config.getboolean(
            "database", "create_if_not_exists", fallback=True
        )
        use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
        busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)

        try:
            logger.info("初始化数据库...")
            initialize_database_and_table(
                logger=logger,
                database_path=Path(database_path_str),
                create_if_not_exists=create_if_not_exists,
                use_wal_mode=use_wal_mode,
                busy_timeout_ms=busy_timeout_ms,
            )
            logger.info("数据库初始化完成")
        except RuntimeError as exc:
            logger.error("数据库初始化失败: %s", str(exc))
            return
    else:
        logger.warning("数据库路径未配置，跳过数据库初始化")

    # 步骤2: 执行注销记录检测任务
    try:
        result = run(logger, config, init_database=False)
        if result.get("ok"):
            logger.info("注销记录检测任务执行成功")
        else:
            logger.error("注销记录检测任务执行失败")
            sys.exit(1)
    except KeyboardInterrupt:
        logger.warning("\n程序被用户中断")
        sys.exit(1)
    except Exception as e:
        logger.error(f"注销记录检测任务执行异常: {e}", exc_info=True)
        sys.exit(1)

    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 注销记录检测任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()

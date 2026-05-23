"""ChiCTR 临床试验数据采集入口。

依次执行 12 个 Worker，每个 Worker 继承 BaseWorker 并实现 execute()。

步骤1: 加载配置与日志
步骤2: 初始化数据库表结构
步骤3: 按配置依次执行各 Worker 并汇总统计
"""

import os
import sys
from pathlib import Path

import databse.models  # noqa: F401 — 注册 ORM 表元数据
from common.config import load_config, load_database_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import get_logger_from_config, load_log_config, setup_logger_from_config
from databse.base import create_tables, init_db
from workers import (
    ArchiveWorker,
    ChangeDownloadWorker,
    ChangeParserWorker,
    ChangeScraperWorker,
    DiseaseWorker,
    DownloadWorker,
    EthicsWorker,
    InstitutionWorker,
    InvestigatorWorker,
    ParserWorker,
    ScraperWorker,
    StatusCheckWorker,
)

_WORKER_CLASSES = [
    ScraperWorker,
    DownloadWorker,
    ParserWorker,
    InstitutionWorker,
    InvestigatorWorker,
    EthicsWorker,
    DiseaseWorker,
    ArchiveWorker,
    ChangeScraperWorker,
    ChangeDownloadWorker,
    ChangeParserWorker,
    StatusCheckWorker,
]


def main() -> None:
    """主函数：加载配置、初始化数据库并依次执行各 Worker。

    Returns:
        None；异常时由 ``__main__`` 块处理键盘中断。
    """
    # region 步骤1: 加载配置与日志
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    log_config = load_log_config(config)
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info("%s 任务开始执行", app_name)
    logger.info("=" * 60)
    # endregion

    # region 步骤2: 初始化数据库表结构
    db_cfg = load_database_config(config, logger)
    logger.info("  初始化数据库表结构")
    init_db(db_path=db_cfg.database_path)
    create_tables()
    logger.info("  数据库表结构初始化完成")
    # endregion

    # region 步骤3: 按配置依次执行各 Worker
    for worker_cls in _WORKER_CLASSES:
        section = worker_cls.SECTION
        name = config.get(section, "name", fallback=section)
        enabled = config.getboolean(section, "enabled", fallback=True)
        if not enabled:
            logger.info("  [%s] 已禁用，跳过", section)
            continue
        logger.info("-" * 60)
        logger.info("  开始执行: %s", name)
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
        logger.info("")
    # endregion

    logger.info("=" * 60)
    logger.info("%s 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

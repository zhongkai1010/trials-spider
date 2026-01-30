"""
CDE 临床试验数据采集

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一加载配置、创建 logger、执行任务）。
1. scraper - 数据抓取
2. update - 滚动更新
3. erratum - 勘误 / 错误处理（占位）
4. parser - 数据解析
5. institution - 机构提取
6. investigator - 研究者提取
7. sponsor - 申办方提取
8. archive - 数据归档
9. check - 文件完整性检查
10. compare - 数据比较
11. unregister - 注销记录检测
12. merge - 文件合并
"""

import os
import sys
from pathlib import Path

from apps.cde.database.db import (
    create_cde_trials_change_logs_table,
    create_cde_trials_deletion_logs_table,
    create_cde_trials_indexes,
    create_cde_trials_institutions_table,
    create_cde_trials_investigators_table,
    create_cde_trials_sponsors_table,
    create_cde_trials_table,
)
from common.config import load_config
from common.database import database_config_from_config, initialize_database_and_table
from common.log import get_log_config_from_config, setup_logger_from_config
from common.worker import worker_mian_run
from workers.archive import run as run_archive  # type: ignore
from workers.check import run as run_check  # type: ignore
from workers.compare import run as run_compare  # type: ignore
from workers.erratum import run as run_erratum  # type: ignore
from workers.institution import run as run_institution  # type: ignore
from workers.investigator import run as run_investigator  # type: ignore
from workers.merge import run as run_merge  # type: ignore
from workers.parser import run as run_parser  # type: ignore
from workers.scraper import run as run_scraper  # type: ignore
from workers.sponsor import run as run_sponsor  # type: ignore
from workers.unregister import run as run_unregister  # type: ignore
from workers.update import run as run_update  # type: ignore


def main():
    """主函数：程序入口，依次调用 worker_mian_run 执行各 worker。"""

    # 加载配置文件
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    # 获取日志配置
    log_config = get_log_config_from_config(config)
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info("药物临床试验登记与公示平台数据采集任务开始执行")
    logger.info("=" * 60)

    # 获取数据库配置
    dataabse_config = database_config_from_config(config)
    table_creators = [
        create_cde_trials_table,
        create_cde_trials_change_logs_table,
        create_cde_trials_deletion_logs_table,
        create_cde_trials_institutions_table,
        create_cde_trials_investigators_table,
        create_cde_trials_sponsors_table,
        create_cde_trials_indexes,
    ]
    logger.info("  初始化数据库表结构")
    initialize_database_and_table(dataabse_config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("scraper", run_scraper, True),
        ("update", run_update, True),
        ("erratum", run_erratum, True),
        ("parser", run_parser, True),
        ("institution", run_institution, True),
        ("investigator", run_investigator, True),
        ("sponsor", run_sponsor, True),
        ("archive", run_archive, True),
        ("check", run_check, True),
        ("compare", run_compare, False),
        ("unregister", run_unregister, True),
        ("merge", run_merge, False),
    ]

    for section, run_func, add_blank_lines in workers:
        worker_mian_run(
            section=section,
            run_func=run_func,
            config_path=config_path,
            add_blank_lines=add_blank_lines,
        )

    logger.info("=" * 60)
    logger.info("药物临床试验登记与公示平台数据采集任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

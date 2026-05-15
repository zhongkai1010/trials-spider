"""
CDE 临床试验数据采集

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一加载配置、创建 logger、执行任务）。
子目录前缀见 `workers/__init__.py`（如 10_compare、9_unregister）；下列为 `main()` 内实际执行顺序。

1. scraper（1_scraper）- 数据抓取
2. update（2_update）- 滚动更新
3. erratum（3_erratum）- 勘误 / 错误处理（占位）
4. compare（10_compare）- 数据比较
5. parser（4_parser）- 数据解析
6. institution（5_institution）- 机构提取
7. investigator（6_investigator）- 研究者提取
8. sponsor（7_sponsor）- 申办方提取
9. archive（8_archive）- 数据归档
10. unregister（9_unregister）- 注销记录检测
"""

import os
import sys
from pathlib import Path

from apps.cde_trial.database.db import (
    create_cde_trials_change_logs_table,
    create_cde_trials_drug_table,
    create_cde_trials_ethics_table,
    create_cde_trials_institutions_table,
    create_cde_trials_investigators_table,
    create_cde_trials_sponsors_table,
    create_cde_trials_table,
)
from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from workers.archive import run as run_archive  # type: ignore
from workers.compare import run as run_compare  # type: ignore
from workers.erratum import run as run_erratum  # type: ignore
from workers.institution import run as run_institution  # type: ignore
from workers.investigator import run as run_investigator  # type: ignore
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
    log_config = load_log_config(config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务开始执行")
    logger.info("=" * 60)

    # 获取数据库配置
    table_creators = [
        create_cde_trials_table,
        create_cde_trials_change_logs_table,
        create_cde_trials_institutions_table,
        create_cde_trials_investigators_table,
        create_cde_trials_sponsors_table,
        create_cde_trials_drug_table,
        create_cde_trials_ethics_table,
    ]
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("scraper", run_scraper, True),
        ("update", run_update, True),
        ("erratum", run_erratum, True),
        ("compare", run_compare, True),
        ("parser", run_parser, True),
        ("institution", run_institution, True),
        ("investigator", run_investigator, True),
        ("sponsor", run_sponsor, True),
        ("archive", run_archive, True),
        ("unregister", run_unregister, False),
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
    logger.info(f"{app_name} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

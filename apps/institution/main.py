"""
机构名称清理与映射

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一加载配置、创建 logger、执行任务）。
1. 1_cde - CDE数据机构名称清理与映射
2. 2_ctr - CTR数据机构名称清理与映射
3. 3_cfdi - CIDF数据机构名称清理与映射
4. 4_cn_pure_cleansing - 机构名称清理与映射
"""

import os
import sys
from pathlib import Path

from apps.institution.database.db import (
    create_trials_areas_table,
    create_trials_institution_cn_eng_mixed_names_table,
    create_trials_institution_cn_pure_names_table,
    create_trials_institution_eng_pure_names_table,
    create_trials_institution_none_lang_names_table,
)
from common.config import load_config
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from workers.cde import run as run_cde  # type: ignore
from workers.cfdi import run as run_cfdi  # type: ignore
from workers.cn_pure_cleansing import run as run_cn_pure_cleansing  # type: ignore
from workers.ctr import run as run_ctr  # type: ignore


def main():
    """主函数：程序入口，依次调用 worker_mian_run 执行各 worker。"""

    app_name = "机构名称清理与映射"

    # 加载配置文件
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    # 获取日志配置
    log_config = load_log_config(config, name=app_name, log_filename="institution.log")
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info(f"{app_name} 任务开始执行")
    logger.info("=" * 60)

    # 获取数据库配置
    table_creators = [
        create_trials_areas_table,
        create_trials_institution_cn_pure_names_table,
        create_trials_institution_cn_eng_mixed_names_table,
        create_trials_institution_eng_pure_names_table,
        create_trials_institution_none_lang_names_table,
    ]
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("1_cde", run_cde, True),
        ("2_ctr", run_ctr, True),
        ("3_cfdi", run_cfdi, True),
        ("4_cn_pure_cleansing", run_cn_pure_cleansing, True),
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

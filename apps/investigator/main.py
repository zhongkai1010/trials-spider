"""
研究者信息清理与映射.

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一加载配置、创建 logger、执行任务）。
1. 1_standard - 标准研究者信息基础数据
2. 2_cde - CDE数据研究者信息清理与映射
3. 3_ctr - CTR数据研究者信息清理与映射
4. 4_institution_name - 机构名称规范化
5. 5_cn_eng_mixed_cleansing - 中英混合研究者名称清洗
6. 6_cn_pure_cleansing - 纯中文研究者名称清洗
7. 7_eng_pure_cleansing - 纯英文研究者名称清洗
8. 8_none_lang_cleansing - 无语言研究者名称清洗
9. 9_classify - 研究者名称分类
10. 10_cn_match - 中文研究者名称匹配
"""

import os
import sys
from pathlib import Path

from apps.investigator.database.db import (
    create_trials_investigator_names_table,
    create_trials_standard_investigators_table,
)
from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from workers.cde import run as run_cde  # type: ignore
from workers.classify import run as run_classify  # type: ignore
from workers.cn_eng_mixed_cleansing import run as run_cn_eng_mixed_cleansing  # type: ignore
from workers.cn_match import run as run_cn_match  # type: ignore
from workers.cn_pure_cleansing import run as run_cn_pure_cleansing  # type: ignore
from workers.ctr import run as run_ctr  # type: ignore
from workers.eng_pure_cleansing import run as run_eng_pure_cleansing  # type: ignore
from workers.institution_name import run as run_institution_name  # type: ignore
from workers.none_lang_cleansing import run as run_none_lang_cleansing  # type: ignore
from workers.standard import run as run_standard  # type: ignore


def main() -> None:
    """主函数：程序入口，依次调用 worker_mian_run 执行各 worker。"""
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    log_config = load_log_config(config)
    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
    logger = setup_logger_from_config(log_config)

    logger.info("=" * 60)
    logger.info("%s 任务开始执行", app_name)
    logger.info("=" * 60)

    table_creators = [
        create_trials_investigator_names_table,
        create_trials_standard_investigators_table,
    ]
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("standard", run_standard, True),
        ("cde", run_cde, True),
        ("ctr", run_ctr, True),
        ("institution_name", run_institution_name, True),
        ("cn_eng_mixed_cleansing", run_cn_eng_mixed_cleansing, True),
        ("cn_pure_cleansing", run_cn_pure_cleansing, True),
        ("eng_pure_cleansing", run_eng_pure_cleansing, True),
        ("none_lang_cleansing", run_none_lang_cleansing, True),
        ("classify", run_classify, True),
        ("cn_match", run_cn_match, True),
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
    logger.info("%s 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)

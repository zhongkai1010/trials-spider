"""
机构名称清理与映射

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一加载配置、创建 logger、执行任务）。
1. 1_cfdi - CFDI数据机构名称清理与映射
2. 2_cde - CDE数据机构名称清理与映射
3. 3_ctr - CTR数据机构名称清理与映射
4. 4_cn_eng_mixed_cleansing - 中英混合名称清洗
5. 5_cn_pure_cleansing - 纯中文名称清洗
6. 6_eng_pure_cleansing - 纯英文名称清洗
7. 7_none_lang_cleansing - 无语言名称清洗
8. 8_classify - 数据分类（按 category 分发到拆分表）
9. 9_cn_match - 中文匹配
10. 10_cn_address - 中文地址解析
11. 11_cn_similarity - 中文相似度匹配
12. 12_cn_classification - 中文机构分类
13. 13_cn_api - 中文机构 API
"""

import os
import sys
from pathlib import Path

from apps.institution.database.db import (
    create_trials_areas_table,
    create_trials_benchmark_institutions_table,
    create_trials_institution_names_table,
    create_trials_institution_similarity_table,
)
from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from workers.cde import run as run_cde  # type: ignore
from workers.cfdi import run as run_cfdi  # type: ignore
from workers.classify import run as run_classify  # type: ignore
from workers.cn_address import run as run_cn_address  # type: ignore
from workers.cn_api import run as run_cn_api  # type: ignore
from workers.cn_classification import run as run_cn_classification  # type: ignore
from workers.cn_eng_mixed_cleansing import run as run_cn_eng_mixed_cleansing  # type: ignore
from workers.cn_match import run as run_cn_match  # type: ignore
from workers.cn_pure_cleansing import run as run_cn_pure_cleansing  # type: ignore
from workers.cn_similarity import run as run_cn_similarity  # type: ignore
from workers.ctr import run as run_ctr  # type: ignore
from workers.eng_pure_cleansing import run as run_eng_pure_cleansing  # type: ignore
from workers.none_lang_cleansing import run as run_none_lang_cleansing  # type: ignore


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
        create_trials_areas_table,
        create_trials_institution_names_table,
        create_trials_benchmark_institutions_table,
        create_trials_institution_similarity_table,
    ]
    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    workers = [
        ("cidf", run_cfdi, True),
        ("cde", run_cde, True),
        ("ctr", run_ctr, True),
        ("cn_eng_mixed_cleansing", run_cn_eng_mixed_cleansing, True),
        ("cn_pure_cleansing", run_cn_pure_cleansing, True),
        ("eng_pure_cleansing", run_eng_pure_cleansing, True),
        ("none_lang_cleansing", run_none_lang_cleansing, True),
        ("classify", run_classify, True),
        ("cn_match", run_cn_match, True),
        ("cn_address", run_cn_address, True),
        ("cn_similarity", run_cn_similarity, True),
        ("cn_classification", run_cn_classification, True),
        ("cn_api", run_cn_api, True),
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

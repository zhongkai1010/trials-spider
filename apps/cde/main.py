"""NMPA 国家药品监督管理局药品审评中心公开信息采集。

执行流程：依次调用各 worker 的 run（由 common.worker.worker_mian_run 统一加载配置、创建 logger、执行任务）。
1. accept - 受理品种目录抓取（``1_accept``）
2. accept_review - 审评进度（``2_accept_review``）
3. review_new - 新报品种公示（``3_review_new``）
4. review_supplement - 补充申请公示（``4_review_supplement``）
5. review_direct - 直接审批公示（``5_review_direct``）
6. consultation - 沟通交流
7. priority - 优先审评
8. breakthrough - 突破性治疗
9. problem - 共性问题公示
10. implicit - 临床试验默示许可
11. market - 上市药品
12. material_api - 原料药登记
13. material_certificate / material_excipient - 药用辅料登记（``13_material_certificate``）
14. material_package / material_packaging - 药包材登记（``14_material_package``）
15. chemical_drug - 中国上市化学药品目录（15_chemical_drug）
16. conditional - 附条件批准品种
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import load_log_config, setup_logger_from_config
from common.worker import run_with_database, worker_mian_run
from database.db import table_creators
from workers import WORKERS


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

    logger.info("  初始化数据库表结构")
    run_with_database(config, table_creators, logger)
    logger.info("  数据库表结构初始化完成")

    for section, run_func, add_blank_lines in WORKERS:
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

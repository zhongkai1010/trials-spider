"""
CDE 临床试验数据采集

执行流程：
1. 读取配置文件并初始化日志系统
2. 调用 run 执行数据抓取任务
3. 调用 run 执行滚动更新任务
4. 调用 run 执行勘误 / 错误处理任务（占位）
5. 调用 run 执行数据解析任务
6. 调用 run 执行机构提取任务
7. 调用 run 执行研究者提取任务
8. 调用 run 执行申办方提取任务
9. 调用 run 执行数据归档任务
10. 调用 run 执行文件完整性检查任务
11. 调用 run 执行数据比较任务
12. 调用 run 执行注销记录检测任务
13. 调用 run 执行文件合并任务
"""

import os
import sys
from pathlib import Path

from workers.scraper import run as run_scraper  # type: ignore
from workers.update import run as run_update  # type: ignore
from workers.erratum import run as run_erratum  # type: ignore
from workers.parser import run as run_parser  # type: ignore
from workers.institution import run as run_institution  # type: ignore
from workers.investigator import run as run_investigator  # type: ignore
from workers.sponsor import run as run_sponsor  # type: ignore
from workers.archive import run as run_archive  # type: ignore
from workers.check import run as run_check  # type: ignore
from workers.compare import run as run_compare  # type: ignore
from workers.unregister import run as run_unregister  # type: ignore
from workers.merge import run as run_merge  # type: ignore

from common.config import load_config
from common.log import run_worker_task, setup_logger_from_config
from constants import APP_NAME


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
    # 步骤1: 读取配置文件并初始化日志系统
    config_path = Path(__file__).parent / "config.ini"

    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    logger = setup_logger_from_config(config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)

    # 步骤2: 调用 run 执行数据抓取任务（根据 scraper.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="scraper",
        run_func=run_scraper,
    )

    # 步骤3: 调用 run_update 执行滚动更新任务（根据 update.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="update",
        run_func=run_update,
    )

    # 步骤4: 调用 run_erratum 执行勘误 / 错误处理任务（根据 erratum.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="erratum",
        run_func=run_erratum,
    )

    # 步骤5: 调用 run_parser 执行数据解析任务（根据 parser.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="parser",
        run_func=run_parser,
    )

    # 步骤6: 调用 run_institution 执行机构提取任务（根据 institution.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="institution",
        run_func=run_institution,
    )

    # 步骤7: 调用 run_investigator 执行研究者提取任务（根据 investigator.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="investigator",
        run_func=run_investigator,
    )

    # 步骤8: 调用 run_sponsor 执行申办方提取任务（根据 sponsor.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="sponsor",
        run_func=run_sponsor,
    )

    # 步骤9: 调用 run_archive 执行数据归档任务（根据 archive.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="archive",
        run_func=run_archive,
    )

    # 步骤10: 调用 run_check 执行文件完整性检查任务（根据 check.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="check",
        run_func=run_check,
    )

    # 步骤11: 调用 run_compare 执行数据比较任务（根据 compare.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="compare",
        run_func=run_compare,
        add_blank_lines=False,
    )

    # 步骤12: 调用 run_unregister 执行注销记录检测任务（根据 unregister.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="unregister",
        run_func=run_unregister,
    )

    # 步骤13: 调用 run_merge 执行文件合并任务（根据 merge.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="merge",
        run_func=run_merge,
        add_blank_lines=False,
    )

    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        # 使用 sys.stderr 输出，避免与 tqdm 进度条冲突
        sys.stderr.write("\n程序被用户中断\n")
        # 强制立即退出进程，避免被阻塞的非守护线程拖住
        os._exit(1)

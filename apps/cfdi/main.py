"""CFDI 临床试验机构备案数据采集

执行流程：
1. 读取配置文件并初始化日志系统
2. 调用 run 执行数据抓取任务（根据 scraper.enabled 决定是否执行）
3. 调用 run 执行注销记录检测任务（根据 unregister.enabled 决定是否执行）
4. 调用 run 执行数据下载任务（根据 download.enabled 决定是否执行）
5. 调用 run 执行数据更新任务（根据 update.enabled 决定是否执行）
6. 调用 run 执行勘误任务（根据 erratum.enabled 决定是否执行）
7. 调用 run 执行数据解析任务（根据 parser.enabled 决定是否执行）
8. 调用 run 执行地址解析任务（根据 address.enabled 决定是否执行）
9. 调用 run 执行省份补全任务（根据 province.enabled 决定是否执行）
10. 调用 run 执行地理编码任务（根据 geocoder.enabled 决定是否执行）
11. 调用 run 执行研究者数据同步任务（根据 investigator.enabled 决定是否执行）
12. 调用 run 执行监督检查数据同步任务（根据 inspection.enabled 决定是否执行）
13. 调用 run 执行数据归档任务（根据 archive.enabled 决定是否执行）
14. 调用 run 执行机构变更比较任务（根据 change.enabled 决定是否执行）
15. 调用 run 执行文件合并任务（根据 merge.enabled 决定是否执行）
"""

import os
import sys
from pathlib import Path

from workers.address import run as run_address  # type: ignore
from workers.archive import run as run_archive  # type: ignore
from workers.change import run as run_change  # type: ignore
from workers.download import run as run_download  # type: ignore
from workers.erratum import run as run_erratum  # type: ignore
from workers.geocoder import run as run_geocoder  # type: ignore
from workers.inspection import run as run_inspection  # type: ignore
from workers.investigator import run as run_investigator  # type: ignore
from workers.merge import run as run_merge  # type: ignore
from workers.parser import run as run_parser  # type: ignore
from workers.province import run as run_province  # type: ignore
from workers.scraper import run as run_scraper  # type: ignore
from workers.unregister import run as run_unregister  # type: ignore
from workers.update import run as run_update  # type: ignore

from common.config import load_config
from common.log import run_worker_task, setup_logger_from_config
from constants import APP_NAME
from database.db import initialize_database_and_table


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

    # 步骤1.5: 初始化数据库
    database_path_str = config.get("database", "database_path", fallback="").strip()
    if database_path_str:
        create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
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

    # 步骤2: 调用 run 执行数据抓取任务（根据 scraper.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="scraper",
        run_func=lambda lg, cfg: run_scraper(lg, cfg, init_database=False),
    )

    # 步骤3: 调用 run 执行注销记录检测任务（根据 unregister.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="unregister",
        run_func=lambda lg, cfg: run_unregister(lg, cfg, init_database=False),
    )

    # 步骤4: 调用 run 执行数据下载任务（根据 download.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="download",
        run_func=lambda lg, cfg: run_download(lg, cfg, init_database=False),
    )

    # 步骤5: 调用 run 执行数据更新任务（根据 update.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="update",
        run_func=lambda lg, cfg: run_update(lg, cfg, init_database=False),
    )

    # 步骤6: 调用 run 执行勘误任务（根据 erratum.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="erratum",
        run_func=lambda lg, cfg: run_erratum(lg, cfg, init_database=False),
    )

    # 步骤7: 调用 run 执行数据解析任务（根据 parser.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="parser",
        run_func=lambda lg, cfg: run_parser(lg, cfg, init_database=False),
    )

    # 步骤8: 调用 run 执行地址解析任务（根据 address.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="address",
        run_func=lambda lg, cfg: run_address(lg, cfg, init_database=False),
    )

    # 步骤9: 调用 run 执行省份补全任务（根据 province.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="province",
        run_func=lambda lg, cfg: run_province(lg, cfg, init_database=False),
    )

    # 步骤10: 调用 run 执行地理编码任务（根据 geocoder.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="geocoder",
        run_func=lambda lg, cfg: run_geocoder(lg, cfg, init_database=False),
    )

    # 步骤11: 调用 run 执行研究者数据同步任务（根据 investigator.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="investigator",
        run_func=lambda lg, cfg: run_investigator(lg, cfg, init_database=False),
    )

    # 步骤12: 调用 run 执行监督检查数据同步任务（根据 inspection.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="inspection",
        run_func=lambda lg, cfg: run_inspection(lg, cfg, init_database=False),
    )

    # 步骤13: 调用 run 执行数据归档任务（根据 archive.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="archive",
        run_func=lambda lg, cfg: run_archive(lg, cfg, init_database=False),
    )

    # 步骤14: 调用 run 执行机构变更比较任务（根据 change.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="change",
        run_func=lambda lg, cfg: run_change(lg, cfg, init_database=False),
        add_blank_lines=False,
    )

    # 步骤15: 调用 run 执行文件合并任务（根据 merge.enabled 决定是否执行）
    run_worker_task(
        logger=logger,
        config=config,
        app_name_value=APP_NAME,
        section="merge",
        run_func=lambda lg, cfg: run_merge(lg, cfg, init_database=False),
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

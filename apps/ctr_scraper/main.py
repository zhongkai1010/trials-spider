import logging
import os
import sys
from pathlib import Path

# 将项目根目录加入 sys.path，便于导入 common 包
# 统一在入口文件处理，避免在子模块中重复插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from tqdm import tqdm

from run import run
from utils.config import build_config, load_config
from utils.constants import (
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from utils.database import initialize_database_and_table
from common.log import (
    restore_handlers_from_config,
    setup_logger_from_config,
)  # type: ignore
from utils.thread import split_page_range

APP_NAME = "CTR临床试验数据采集"


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行流程：
    1. 读取配置文件并初始化日志系统
    2. 解析配置参数
    3. 提取并验证配置参数
    4. 初始化数据库和表结构
    5. 分配任务并构造线程参数
    6. 创建进度条
    7. 执行多线程任务
    8. 汇总统计结果
    """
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
    logger.info("步骤1: 配置文件读取，日志系统初始化，配置文件路径 = %s", config_path)

    # 步骤2: 解析配置参数
    scraper_config = build_config(config, config_path)

    # 步骤3: 提取并验证配置参数
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)
    database_path = scraper_config.get("database_path")
    base_url = scraper_config.get("base_url", "")
    use_wal_mode = scraper_config.get("use_wal_mode", True)

    if not database_path or str(database_path) == "":
        logger.error("步骤3失败: 数据库路径未配置")
        return

    logger.info(
        "步骤3: 配置参数提取，起始页 = %d，结束页 = %d，线程数 = %d，数据库路径 = %s",
        start_page,
        end_page,
        max_workers,
        database_path,
    )

    # 步骤4: 初始化数据库和表结构
    try:
        database_path_str = initialize_database_and_table(
            logger, database_path, create_if_not_exists=True, use_wal_mode=use_wal_mode
        )
        logger.info("步骤4: 数据库和表结构初始化，数据库路径 = %s", database_path_str)
    except Exception as e:
        logger.error("步骤4失败: 数据库初始化失败: %s", e)
        return

    # 步骤5: 分配任务并构造线程参数
    tasks = split_page_range(start_page, end_page, max_workers)
    total_pages = end_page - start_page + 1
    task_count = len(tasks)

    thread_args = [
        (start, end, i + 1, database_path_str, base_url, scraper_config, None, logger)
        for i, (start, end) in enumerate(tasks)
    ]

    logger.info(
        "步骤5: 任务参数构造，总页面数 = %d，任务数 = %d", total_pages, task_count
    )
    for i, (start, end) in enumerate(tasks, 1):
        logger.info("  - 任务 %d: 第 %d 页到第 %d 页", i, start, end)

    # 步骤6: 创建进度条
    pages_pbar = tqdm(total=total_pages, desc=APP_NAME, unit="页")
    logger.info("步骤6: 进度条创建，总页数 = %d", total_pages)

    # 步骤7: 执行多线程任务

    try:
        # 更新 thread_args，添加进度条
        thread_args_with_pbar = [
            (
                start,
                end,
                thread_id,
                database_path_str,
                base_url,
                scraper_config,
                pages_pbar,
                logger,
            )
            for start, end, thread_id, _, _, _, _, _ in thread_args
        ]
        results = run(
            logger=logger,
            thread_args=thread_args_with_pbar,
            max_workers=max_workers,
        )
    finally:
        pages_pbar.close()
        restore_handlers_from_config(logger, config, clear_all=False)

    total_success = int(
        sum(r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict))
    )
    total_error = int(
        sum(r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict))
    )
    total_processed = int(
        sum(
            r.get(RESULT_KEY_TOTAL_PROCESSED, 0) for r in results if isinstance(r, dict)
        )
    )
    logger.info(
        "步骤7: 多线程任务执行，处理页数 = %d，成功 = %d，失败 = %d",
        total_processed,
        total_success,
        total_error,
    )

    # 步骤8: 汇总统计结果
    logger.info(
        "步骤8: 统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        total_processed,
        total_success,
        total_error,
    )

    # 显示程序结束信息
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

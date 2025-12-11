import os
from pathlib import Path
from tqdm import tqdm

from utils.config import load_config, build_config
from utils.log import (
    restore_handlers_from_config,
    setup_logger_from_config,
    remove_console_handlers,
)
from utils.database import initialize_database_and_table
from utils.thread import split_page_range
from utils.constants import (
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from run import run

APP_NAME = "CTR临床试验数据采集"


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行步骤：
    1. 读取配置文件
    2. 初始化日志对象
    3. 读取抓取配置
    4. 初始化数据库和表结构
    5. 调用运行逻辑
    """
    # 步骤1: 获取配置文件路径（相对于当前文件）
    config_path = Path(__file__).parent / "config.ini"

    # 步骤2: 读取配置文件
    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    # 步骤3: 根据配置文件初始化日志对象
    logger = setup_logger_from_config(config, APP_NAME)

    # 显示程序启动信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)

    # TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
    # 步骤4: 读取抓取配置并记录关键配置
    scraper_config = build_config(config, config_path)
    logger.info("步骤4完成: 配置参数解析完成")

    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)
    database_path = scraper_config.get("database_path")
    base_url = scraper_config.get("base_url", "")
    use_wal_mode = scraper_config.get("use_wal_mode", True)
    db_batch_enabled = scraper_config.get("db_batch_enabled", True)
    headless = scraper_config.get("headless", True)

    logger.info("  - 起始页数: %d", start_page)
    logger.info("  - 结束页数: %d", end_page)
    logger.info("  - 线程数: %d", max_workers)
    logger.info("  - 数据库路径: %s", database_path)
    logger.info("  - 基础URL: %s", base_url)
    logger.info("  - WAL模式: %s", "启用" if use_wal_mode else "禁用")
    logger.info("  - 批量操作: %s", "启用" if db_batch_enabled else "禁用")
    logger.info("  - 无头模式: %s", "启用" if headless else "禁用")

    # 步骤5: 初始化数据库和表结构
    logger.info("步骤5开始: 初始化数据库和表结构...")
    if not database_path or str(database_path) == "":
        logger.error("步骤5失败: 数据库路径未配置")
        return
    try:
        database_path_str = initialize_database_and_table(
            logger, database_path, create_if_not_exists=True, use_wal_mode=use_wal_mode
        )
        logger.info(
            "步骤5完成: 数据库和表结构初始化成功，数据库路径 = %s", database_path_str
        )
    except Exception as e:
        logger.error("步骤5失败: 数据库初始化失败: %s", e)
        return

    # TODO #33: 断点续传功能 - 支持断点续传，记录已处理页面，从断点处继续
    # 步骤6: 分配任务并记录任务分配信息
    logger.info("步骤6开始: 分配任务...")
    tasks = split_page_range(start_page, end_page, max_workers)
    total_pages = end_page - start_page + 1
    logger.info("步骤6完成: 任务分配完成")
    logger.info("  - 总页面数: %d", total_pages)
    logger.info("  - 任务分配: %d 个任务", len(tasks))
    for i, (start, end) in enumerate(tasks, 1):
        logger.info("  - 任务 %d: 第 %d 页到第 %d 页", i, start, end)

    # 构建线程参数
    thread_args = [
        (start, end, i + 1, database_path_str, base_url, scraper_config, None, logger)
        for i, (start, end) in enumerate(tasks)
    ]

    # 仅保留文件日志，将控制台日志移除，保证终端只显示 tqdm 进度条
    remove_console_handlers(logger)

    # 步骤7: 运行多线程任务，使用 tqdm 展示实时进度
    logger.info("步骤7开始: 执行多线程任务")
    pages_pbar = tqdm(total=total_pages, desc=APP_NAME, unit="页")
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
            scraper_config=scraper_config,
            logger=logger,
            thread_args=thread_args_with_pbar,
            max_workers=max_workers,
            pages_pbar=pages_pbar,
        )
    finally:
        pages_pbar.close()

    # 步骤8: 汇总统计结果
    logger.info("步骤8开始: 汇总统计结果")
    total_success = sum(
        r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_processed = sum(
        r.get(RESULT_KEY_TOTAL_PROCESSED, 0) for r in results if isinstance(r, dict)
    )
    logger.info("步骤8完成: 统计结果汇总完成")
    logger.info("  - 总处理: %d", total_processed)
    logger.info("  - 成功: %d", total_success)
    logger.info("  - 失败: %d", total_error)

    logger.info("步骤7完成: 多线程任务执行完成")

    # 恢复日志处理器
    restore_handlers_from_config(logger, config, clear_all=False)

    # 显示程序结束信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
        # 强制立即退出进程，避免被阻塞的非守护线程拖住
        os._exit(1)

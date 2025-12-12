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
from utils.log import (
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)
from utils.thread import split_page_range

APP_NAME = "CTR临床试验数据采集"


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行流程：
    1. 获取配置文件路径
    2. 读取配置文件
    3. 初始化日志系统
    4. 解析配置参数
    5. 提取并验证配置参数
    6. 初始化数据库和表结构
    7. 分配任务并构造线程参数
    8. 创建进度条并移除控制台日志处理器
    9. 执行多线程任务
    10. 汇总统计结果并恢复日志处理器
    """
    # 步骤1: 获取配置文件路径（相对于当前文件）
    config_path = Path(__file__).parent / "config.ini"

    # 步骤2: 读取配置文件
    # 注意：在 logger 创建之前，使用临时 logger 记录错误
    temp_logger = logging.getLogger(APP_NAME)
    if not temp_logger.handlers:
        temp_logger.addHandler(logging.StreamHandler())
        temp_logger.setLevel(logging.WARNING)

    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        temp_logger.warning(f"警告: {exc}")
        return

    # 步骤3: 根据配置文件初始化日志对象
    logger = setup_logger_from_config(config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)
    logger.info("步骤1完成: 配置文件路径 = %s", config_path)
    logger.info("步骤2完成: 配置文件读取成功")
    logger.info("步骤3完成: 日志系统初始化成功，logger名称 = %s", APP_NAME)

    # 步骤4: 使用统一的 build_config() 函数解析所有配置（包含配置验证）
    logger.info("步骤4开始: 解析配置参数...")
    scraper_config = build_config(config, config_path)
    logger.info("步骤4完成: 配置参数解析完成")

    # 步骤5: 提取并验证配置参数
    logger.info("步骤5开始: 提取并验证配置参数...")
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)
    database_path = scraper_config.get("database_path")
    base_url = scraper_config.get("base_url", "")
    use_wal_mode = scraper_config.get("use_wal_mode", True)
    db_batch_enabled = scraper_config.get("db_batch_enabled", True)
    headless = scraper_config.get("headless", True)

    if not database_path or str(database_path) == "":
        logger.error("步骤5失败: 数据库路径未配置")
        return

    logger.info("步骤5完成: 配置参数提取完成")
    logger.info("  - 起始页数: %d", start_page)
    logger.info("  - 结束页数: %d", end_page)
    logger.info("  - 线程数: %d", max_workers)
    logger.info("  - 数据库路径: %s", database_path)
    logger.info("  - 基础URL: %s", base_url)
    logger.info("  - WAL模式: %s", "启用" if use_wal_mode else "禁用")
    logger.info("  - 批量操作: %s", "启用" if db_batch_enabled else "禁用")
    logger.info("  - 无头模式: %s", "启用" if headless else "禁用")

    # 步骤6: 初始化数据库和表结构
    logger.info("步骤6开始: 初始化数据库和表结构...")
    try:
        database_path_str = initialize_database_and_table(
            logger, database_path, create_if_not_exists=True, use_wal_mode=use_wal_mode
        )
        logger.info(
            "步骤6完成: 数据库和表结构初始化成功，数据库路径 = %s", database_path_str
        )
    except Exception as e:
        logger.error("步骤6失败: 数据库初始化失败: %s", e)
        return

    # 步骤7: 分配任务并构造线程参数
    logger.info("步骤7开始: 分配任务并构造线程参数...")
    tasks = split_page_range(start_page, end_page, max_workers)
    total_pages = end_page - start_page + 1
    task_count = len(tasks)

    thread_args = [
        (start, end, i + 1, database_path_str, base_url, scraper_config, None, logger)
        for i, (start, end) in enumerate(tasks)
    ]

    logger.info("步骤7完成: 任务分配完成")
    logger.info("  - 总页面数: %d", total_pages)
    logger.info("  - 任务分配: %d 个任务", task_count)
    for i, (start, end) in enumerate(tasks, 1):
        logger.info("  - 任务 %d: 第 %d 页到第 %d 页", i, start, end)

    # 步骤8: 创建进度条
    logger.info("步骤8开始: 创建进度条...")

    pages_pbar = tqdm(total=total_pages, desc=APP_NAME, unit="页")
    logger.info("步骤8完成: 进度条创建完成，总页数 = %d", total_pages)

    # 步骤9: 执行多线程任务
    logger.info("步骤9开始: 执行多线程任务...")

    # 移除控制台日志处理器
    remove_console_handlers(logger)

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

    # 恢复日志处理器
    restore_handlers_from_config(logger, config, clear_all=False)

    logger.info("步骤9完成: 多线程任务执行完成")

    # 步骤10: 汇总统计结果并恢复日志处理器
    logger.info("步骤10开始: 汇总统计结果...")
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
    logger.info("步骤10完成: 统计结果汇总完成")
    logger.info("  - 总处理: %d", total_processed)
    logger.info("  - 成功: %d", total_success)
    logger.info("  - 失败: %d", total_error)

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

"""
CFDI 临床试验机构备案数据下载主程序

执行流程：
1. 读取配置文件并初始化日志系统
2. 读取并打印完整配置信息
3. 初始化数据库
4. 获取未下载数据总数
5. 分配任务
6. 调用运行逻辑
"""

import os
from pathlib import Path
from tqdm import tqdm

from common.log import (
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)
from common.sqlite import DatabaseConfig, SQLiteClient

from utils.config import load_config, build_config
from utils.database import get_cfdi_institutions_undownloaded_count
from utils.thread import split_tasks
from utils.constants import (
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from run import run

APP_NAME = "CFDI临床试验机构备案数据下载"


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行步骤：
    1. 读取配置文件
    2. 初始化日志对象
    3. 读取下载配置
    4. 初始化数据库
    5. 获取未下载数据总数
    6. 分配任务
    7. 调用运行逻辑
    """
    # 步骤1: 读取配置文件
    config_path = Path(__file__).parent / "config.ini"
    try:
        app_config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    # 步骤2: 初始化日志对象
    logger = setup_logger_from_config(app_config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)
    logger.info("步骤1: 配置文件读取完成，路径 = %s", config_path)

    # 步骤3: 解析下载配置
    download_config = build_config(app_config, config_path)
    logger.info("步骤2: 配置参数解析完成")

    max_workers = download_config.get("max_workers", 10)
    database_path = download_config.get("database_path")
    download_path = download_config.get("download_path")
    base_url = download_config.get("base_url", "")
    use_wal_mode = download_config.get("use_wal_mode", True)
    db_batch_enabled = download_config.get("db_batch_enabled", True)

    logger.info(
        "步骤3: 关键配置，线程数 = %d，数据库 = %s，下载路径 = %s，基础URL = %s，WAL = %s，批量 = %s",
        max_workers,
        database_path,
        download_path,
        base_url,
        "启用" if use_wal_mode else "禁用",
        "启用" if db_batch_enabled else "禁用",
    )

    # 步骤4: 初始化数据库
    if not database_path or str(database_path) == "":
        logger.error("步骤4失败: 数据库路径未配置")
        return
    try:
        database_path_str = str(database_path)
        logger.info("步骤4: 数据库路径确认，路径 = %s", database_path_str)
    except (ValueError, OSError, RuntimeError) as e:
        logger.error("步骤4失败: 数据库路径处理失败: %s", e)
        return

    # 步骤5: 确保下载目录存在
    if not download_path or str(download_path) == "":
        logger.error("步骤5失败: 下载路径未配置")
        return
    try:
        download_path.mkdir(parents=True, exist_ok=True)
        logger.info("步骤5: 下载目录准备完成，路径 = %s", download_path)
    except (ValueError, OSError, RuntimeError) as e:
        logger.error("步骤5失败: 下载目录创建失败: %s", e)
        return

    # 步骤6: 获取未下载的数据总数
    db_config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    db = SQLiteClient(database_path_str, db_config)
    try:
        total_count = get_cfdi_institutions_undownloaded_count(db)
        logger.info("步骤6: 未下载数据统计，总数 = %d", total_count)
    finally:
        db.close()

    # 如果没有需要下载的数据，提前结束
    if total_count == 0:
        logger.info("没有需要下载的数据，任务结束")
        return

    # 步骤7: 根据 max_workers 分配任务范围
    tasks = split_tasks(total_count, max_workers, start_index=0)
    logger.info("步骤7: 任务分配，总数 = %d，任务数 = %d", total_count, len(tasks))
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(
            "步骤7: 任务 %d，索引范围 = [%d, %d]，处理数量 = %d",
            i,
            start,
            end,
            end - start + 1,
        )

    # 构建线程参数（end_index 不包含，所以用 end + 1）
    thread_args = [
        (
            start,
            end + 1,
            i + 1,
            database_path_str,
            base_url,
            download_path,
            download_config,
            logger,
            None,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 仅保留文件日志，将控制台日志移除，保证终端只显示 tqdm 进度条
    remove_console_handlers(logger)

    # 步骤8: 运行多线程任务，使用 tqdm 展示实时进度
    logger.info(
        "步骤8: 执行多线程下载任务，总数 = %d，线程数 = %d", total_count, max_workers
    )
    logger.info("-" * 60)
    institutions_pbar = tqdm(total=total_count, desc=APP_NAME, unit="页")
    try:
        # 更新 thread_args，添加进度条
        thread_args_with_pbar = [
            (
                start,
                end + 1,
                thread_id,
                database_path_str,
                base_url,
                download_path,
                download_config,
                logger,
                institutions_pbar,
            )
            for start, end, thread_id, _, _, _, _, _, _ in thread_args
        ]
        results = run(
            download_config=download_config,
            logger=logger,
            thread_args=thread_args_with_pbar,
            max_workers=max_workers,
            institutions_pbar=institutions_pbar,
        )
    except KeyboardInterrupt:
        logger.warning("下载任务被用户中断")
        raise SystemExit("用户中断下载任务")
    except SystemExit:
        logger.warning("下载任务被中断")
        raise
    finally:
        institutions_pbar.close()

    # 步骤9: 汇总统计结果
    total_success = sum(
        r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_processed = sum(
        r.get(RESULT_KEY_TOTAL_PROCESSED, 0) for r in results if isinstance(r, dict)
    )
    logger.info(
        "步骤9: 统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        total_processed,
        total_success,
        total_error,
    )
    logger.info("-" * 60)

    # 恢复日志处理器
    restore_handlers_from_config(logger, app_config, clear_all=False)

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

"""
CFDI 临床试验机构备案数据解析主程序

执行流程：
1. 读取配置文件并初始化日志系统
2. 读取并打印完整配置信息
3. 初始化数据库
4. 从数据库读取待处理数据
5. 分配任务
6. 调用运行逻辑
"""

import os
from multiprocessing import cpu_count
from pathlib import Path
from tqdm import tqdm

from common.log import (
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)
from common.sqlite import DatabaseConfig, SQLiteClient

from utils.config import ParserConfig, build_config, load_config
from utils.database import (
    get_cfdi_institutions_unanalyzed_count,
    get_cfdi_institutions_unanalyzed_data,
)
from utils.process import split_tasks
from utils.constants import RESULT_KEY_ERROR_COUNT, RESULT_KEY_SUCCESS_COUNT
from run import run
from task import FileProcessOptions

APP_NAME = "CFDI临床试验机构备案数据解析"


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行步骤：
    1. 读取配置文件
    2. 初始化日志对象
    3. 读取解析配置
    4. 初始化数据库
    5. 从数据库读取待处理数据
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

    # 步骤3: 解析配置
    parser_config: ParserConfig = build_config(app_config, config_path)
    logger.info("步骤2: 配置参数解析完成")
    logger.info("  - HTML 文件目录: %s", parser_config.html_dir)
    logger.info("  - 数据库路径: %s", parser_config.database_path)
    logger.info("  - 公共库文件目录: %s", parser_config.save_dir)
    logger.info("  - WAL 模式: %s", parser_config.use_wal_mode)

    # 步骤4: 验证必需路径
    if (
        not parser_config.html_dir
        or str(parser_config.html_dir) == ""
        or not parser_config.database_path
        or str(parser_config.database_path) == ""
    ):
        logger.error("步骤3失败: HTML 文件目录或数据库路径不能为空")
        return
    if not parser_config.html_dir.exists():
        logger.error("步骤3失败: HTML 文件目录不存在 - %s", parser_config.html_dir)
        return
    logger.info("步骤3: 必需路径验证通过")

    # 步骤5: 初始化数据库
    try:
        database_path_str = str(parser_config.database_path)
        logger.info("步骤4: 数据库路径确认，路径 = %s", database_path_str)
    except (ValueError, OSError, RuntimeError) as e:
        logger.error("步骤4失败: 数据库路径处理失败: %s", e)
        return

    # 步骤6: 从数据库读取待处理数据
    db_config = DatabaseConfig(
        use_wal_mode=parser_config.use_wal_mode,
        create_if_not_exists=False,
    )
    db = SQLiteClient(database_path_str, db_config)
    try:
        total_count = get_cfdi_institutions_unanalyzed_count(db)
        logger.info("步骤5: 待处理数据统计，总数 = %d", total_count)

        if total_count == 0:
            logger.info("没有需要处理的数据，任务结束")
            return

        # 获取所有待处理的备案号（不限制数量）
        all_data = get_cfdi_institutions_unanalyzed_data(db, limit=None, offset=0)
        registration_numbers = [row[0] for row in all_data]
        logger.info(
            "步骤5: 待处理数据读取完成，备案号数量 = %d", len(registration_numbers)
        )
    finally:
        db.close()

    # 步骤7: 根据 max_workers 分配任务范围
    max_workers = parser_config.max_workers
    if max_workers is None:
        cpu_count_val = cpu_count()
        max_workers = cpu_count_val
        logger.info(
            "步骤6: 并发进程数自动设置为 CPU 核心数，CPU 核心数 = %d，并发进程数 = %d",
            cpu_count_val,
            max_workers,
        )
    else:
        max_workers = int(max_workers)

    if max_workers < 1:
        max_workers = 1

    tasks = split_tasks(total_count, max_workers, start_index=0)
    task_count = len(tasks)
    logger.info("步骤6: 任务分配，总数 = %d，任务数 = %d", total_count, task_count)
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(
            "步骤6: 任务 %d，索引范围 = [%d, %d]，处理数量 = %d",
            i,
            start,
            end,
            end - start + 1,
        )

    # 步骤8: 构造任务参数
    save_dir_str = str(parser_config.save_dir) if parser_config.save_dir else None
    options = FileProcessOptions(
        database_path=database_path_str,
        html_dir=str(parser_config.html_dir),
        save_dir=save_dir_str,
        use_wal_mode=parser_config.use_wal_mode,
    )

    task_args = [
        (
            registration_numbers,
            start,
            end,
            i + 1,
            options,
        )
        for i, (start, end) in enumerate(tasks)
    ]
    logger.info("步骤7: 任务参数构造完成")
    logger.info("  - 并发进程数: %d", max_workers)
    logger.info("  - 任务总数: %d", task_count)

    # 步骤9: 创建进度条
    pbar = tqdm(
        total=total_count,
        desc=APP_NAME,
        unit="条",
        ncols=120,
        position=0,
        leave=True,
    )
    logger.info("步骤8: 进度条创建完成，总数据数 = %d", total_count)

    # 步骤10: 调用运行逻辑执行多进程解析任务
    logger.info("步骤9: 执行多进程解析任务...")
    remove_console_handlers(logger)
    try:
        results = run(
            logger=logger,
            max_workers=max_workers,
            task_args=task_args,
            pbar=pbar,
        )
    except SystemExit:
        logger.warning("解析任务被中断")
        raise
    finally:
        pbar.close()
        restore_handlers_from_config(logger, app_config, clear_all=False)

    # 步骤11: 汇总统计结果
    total_success = sum(
        int(r.get(RESULT_KEY_SUCCESS_COUNT, 0)) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        int(r.get(RESULT_KEY_ERROR_COUNT, 0)) for r in results if isinstance(r, dict)
    )
    logger.info(
        "步骤10: 统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        total_success + total_error,
        total_success,
        total_error,
    )
    logger.info("-" * 60)

    # 显示程序结束信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
        os._exit(1)

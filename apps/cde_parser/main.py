import logging
import os
import sys
from pathlib import Path

from tqdm import tqdm

from run import run
from utils.config import build_parser_config, load_config, validate_parser_config
from utils.database import initialize_database_and_table
from utils.file import get_html_files, process_and_validate_file_list
from utils.log import (
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)
from utils.process import split_tasks

APP_NAME = "解析CDE临床试验文件"


def main():
    """
    apps/cde_parser 主函数入口

    执行流程：
    1. 获取配置文件路径
    2. 读取配置文件
    3. 初始化日志系统
    4. 解析配置参数
    5. 验证必需路径
    6. 初始化数据库和表结构
    7. 获取并处理 HTML 文件列表
    8. 构造任务参数（包含并发进程数配置）
    9. 创建进度条
    10. 执行多进程解析任务
    11. 恢复日志处理器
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

    # 步骤3: 初始化日志对象
    logger = setup_logger_from_config(config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)
    logger.info("步骤1完成: 配置文件路径 = %s", config_path)
    logger.info("步骤2完成: 配置文件读取成功")
    logger.info("步骤3完成: 日志系统初始化成功，logger名称 = %s", APP_NAME)

    # 步骤4: 读取解析配置并提取参数
    parser_config = build_parser_config(config)
    try:
        validate_parser_config(parser_config)
    except ValueError as exc:
        logger.error("步骤4失败: %s", str(exc))
        return

    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")
    create_if_not_exists = parser_config.get("create_if_not_exists", True)
    use_wal_mode = parser_config.get("use_wal_mode", True)
    sort_by = parser_config.get("sort_by", "name")
    sort_order = parser_config.get("sort_order", "asc")
    logger.info("步骤4完成: 配置参数解析完成")
    logger.info("  - 解析目录: %s", parser_dir)
    logger.info("  - 数据库路径: %s", database_path)
    logger.info("  - 删除源文件: %s", delete_source_file)
    logger.info("  - 保存目录: %s", save_dir)
    logger.info("  - 自动创建数据库: %s", create_if_not_exists)
    logger.info("  - WAL模式: %s", use_wal_mode)
    logger.info("  - 排序方式: %s (%s)", sort_by, sort_order)

    # 步骤5: 验证必需路径
    if parser_dir is None or database_path is None:
        logger.error("步骤5失败: 解析目录或数据库路径不能为空")
        return
    logger.info("步骤5完成: 必需路径验证通过")

    # 步骤6: 初始化数据库和表结构
    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
        )
        logger.info(
            "步骤6完成: 数据库和表结构初始化成功，数据库路径 = %s", database_path_str
        )
    except RuntimeError as exc:
        logger.error("步骤6失败: %s", str(exc))
        return

    # 步骤7: 获取并排序 HTML 文件列表
    file_list = get_html_files(parser_dir)
    file_list = process_and_validate_file_list(
        file_list=file_list,
        logger=logger,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    if file_list is None:
        logger.error("步骤7失败: 文件列表获取或验证失败")
        return
    total_files_all = len(file_list)
    logger.info("步骤7完成: HTML文件列表处理完成，文件总数 = %d", total_files_all)

    # 步骤8: 构造任务参数（包含并发进程数配置）
    max_workers = parser_config.get("max_workers", 1)
    max_workers = int(max_workers) if max_workers else 1
    if max_workers < 1:
        max_workers = 1

    save_dir_str = str(save_dir) if save_dir else None
    file_list_str = [str(f) for f in file_list]
    tasks = split_tasks(total_files_all, max_workers, start_index=0)
    task_count = len(tasks)

    task_args = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            database_path_str,
            delete_source_file,
            save_dir_str,
            use_wal_mode,
        )
        for i, (start, end) in enumerate(tasks)
    ]
    logger.info("步骤8完成: 任务参数构造完成")
    logger.info("  - 并发进程数: %d", max_workers)
    logger.info("  - 任务总数: %d", task_count)
    logger.info("  - 文件列表长度: %d", len(file_list_str))
    logger.info(
        "  - 每个任务平均处理文件数: %.1f",
        total_files_all / task_count if task_count > 0 else 0,
    )

    # 步骤9: 创建进度条
    pbar = tqdm(
        total=total_files_all,
        desc=APP_NAME,
        unit="文件",
        ncols=120,
        position=0,
        leave=True,
    )
    logger.info("")
    logger.info("步骤9完成: 进度条创建完成，总文件数 = %d", total_files_all)

    # 步骤10: 调用运行逻辑执行多进程解析任务
    logger.info("步骤10开始: 执行多进程解析任务...")
    remove_console_handlers(logger)
    try:
        run(
            logger=logger,
            max_workers=max_workers,
            task_args=task_args,
            pbar=pbar,
        )
    except SystemExit:
        logger.warning("解析任务被中断")
        raise
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("步骤10完成: 多进程解析任务执行完成")

    # 步骤11: 恢复日志处理器（已在 finally 中完成，这里仅记录）
    logger.info("步骤11完成: 日志处理器恢复完成")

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
        os._exit(1)

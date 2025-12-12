import os
import sys
from pathlib import Path

from tqdm import tqdm

# 将项目根目录加入 sys.path，便于导入 common 包
# 统一在入口文件处理，避免在子模块中重复插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.log import (
    restore_handlers_from_config,
    setup_logger_from_config,
)  # type: ignore

from run import run
from utils.config import build_parser_config, load_config, validate_parser_config
from utils.database import initialize_database_and_table
from utils.file import get_html_files, process_and_validate_file_list
from utils.process import split_tasks

APP_NAME = "解析CDE临床试验文件"


def main():
    """
    apps/cde_parser 主函数入口

    执行流程：
    1. 读取配置文件并初始化日志系统
    2. 解析配置参数
    3. 验证必需路径
    4. 初始化数据库和表结构
    5. 获取并处理 HTML 文件列表
    6. 构造任务参数（包含并发线程数配置）
    7. 创建进度条
    8. 执行多线程解析任务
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
    parser_config = build_parser_config(config)
    try:
        validate_parser_config(parser_config)
    except ValueError as exc:
        logger.error("步骤2失败: %s", str(exc))
        return

    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")
    create_if_not_exists = parser_config.get("create_if_not_exists", True)
    use_wal_mode = parser_config.get("use_wal_mode", True)
    sort_by = parser_config.get("sort_by", "name")
    sort_order = parser_config.get("sort_order", "asc")
    max_workers = parser_config.get("max_workers", 1)
    max_workers = int(max_workers) if max_workers else 1
    if max_workers < 1:
        max_workers = 1
    logger.info("步骤2: 配置参数解析，线程数 = %d", max_workers)

    # 步骤3: 验证必需路径
    if parser_dir is None or database_path is None:
        logger.error("步骤3失败: 解析目录或数据库路径不能为空")
        return

    # 步骤4: 初始化数据库和表结构
    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
        )
        logger.info("步骤4: 数据库和表结构初始化，数据库路径 = %s", database_path_str)
    except RuntimeError as exc:
        logger.error("步骤4失败: %s", str(exc))
        return

    # 步骤5: 获取并排序 HTML 文件列表
    file_list = get_html_files(parser_dir)
    file_list = process_and_validate_file_list(
        file_list=file_list,
        logger=logger,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    if file_list is None:
        logger.error("步骤5失败: 文件列表获取或验证失败")
        return
    total_files_all = len(file_list)
    logger.info("步骤5: HTML文件列表处理，文件总数 = %d", total_files_all)

    # 步骤6: 构造任务参数（包含并发线程数配置）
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
    logger.info(
        "步骤6: 任务参数构造，线程数 = %d，任务数 = %d", max_workers, task_count
    )

    # 步骤7: 创建进度条
    pbar = tqdm(
        total=total_files_all,
        desc=APP_NAME,
        unit="文件",
        ncols=120,
        position=0,
        leave=True,
    )
    logger.info("步骤7: 进度条创建，总文件数 = %d", total_files_all)

    # 步骤8: 调用运行逻辑执行多线程解析任务
    try:
        run(
            logger=logger,
            max_workers=max_workers,
            task_args=task_args,
            pbar=pbar,
        )
        processed_count = pbar.n
        logger.info(
            "步骤8: 多线程解析任务执行，处理文件数 = %d/%d",
            processed_count,
            total_files_all,
        )
    except SystemExit:
        logger.warning("解析任务被中断")
        raise
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)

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

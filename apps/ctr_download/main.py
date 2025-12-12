import os
import sys
from pathlib import Path
from tqdm import tqdm

# 将项目根目录加入 sys.path，便于导入 common 包
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.log import (  # type: ignore
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)
from common.sqlite import DatabaseConfig, SQLiteClient  # type: ignore

from utils.config import load_config, build_config
from utils.database import (
    initialize_database_and_table,
    get_ctr_trials_undownloaded_count,
)
from utils.thread import split_tasks
from utils.log import (
    format_task_range,
    format_download_start,
)
from utils.constants import (
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from run import run

APP_NAME = "CTR临床试验页面下载"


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
    # 步骤1: 获取配置文件路径（相对于当前文件）
    config_path = Path(__file__).parent / "config.ini"

    # 步骤2: 读取配置文件
    try:
        app_config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    # 步骤3: 根据配置文件初始化日志对象
    logger = setup_logger_from_config(app_config, APP_NAME)

    # 显示程序启动信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)

    # TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
    # 步骤4: 读取下载配置并记录关键配置
    download_config = build_config(app_config, config_path)
    logger.info("步骤4完成: 配置参数解析完成")

    max_workers = download_config.get("max_workers", 10)
    database_path = download_config.get("database_path")
    download_path = download_config.get("download_path")
    base_url = download_config.get("base_url", "")
    use_wal_mode = download_config.get("use_wal_mode", True)
    db_batch_enabled = download_config.get("db_batch_enabled", True)
    headless = download_config.get("headless", True)

    logger.info("  - 线程数: %d", max_workers)
    logger.info("  - 数据库路径: %s", database_path)
    logger.info("  - 下载保存路径: %s", download_path)
    logger.info("  - 基础URL: %s", base_url)
    logger.info("  - WAL模式: %s", "启用" if use_wal_mode else "禁用")
    logger.info("  - 批量操作: %s", "启用" if db_batch_enabled else "禁用")
    logger.info("  - 无头模式: %s", "启用" if headless else "禁用")

    # 步骤5: 初始化数据库
    logger.info("步骤5开始: 初始化数据库...")
    if not database_path or str(database_path) == "":
        logger.error("步骤5失败: 数据库路径未配置")
        return
    try:
        database_path_str = initialize_database_and_table(
            logger, database_path, create_if_not_exists=False, use_wal_mode=use_wal_mode
        )
        logger.info("步骤5完成: 数据库初始化成功，数据库路径 = %s", database_path_str)
    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        logger.error("步骤5失败: 数据库初始化失败: %s", e)
        return

    # 步骤6: 确保下载目录存在
    logger.info("步骤6开始: 确保下载目录存在...")
    if not download_path or str(download_path) == "":
        logger.error("步骤6失败: 下载路径未配置")
        return
    try:
        download_path.mkdir(parents=True, exist_ok=True)
        logger.info("步骤6完成: 下载目录准备完成，路径 = %s", download_path)
    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        logger.error("步骤6失败: 下载目录创建失败: %s", e)
        return

    # 步骤7: 连接数据库，获取未下载的数据总数
    logger.info("步骤7开始: 获取未下载的数据总数...")
    db_config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    db = SQLiteClient(database_path_str, db_config)
    try:
        total_count = get_ctr_trials_undownloaded_count(db)
        logger.info("步骤7完成: 找到 %d 条未下载的数据", total_count)
    finally:
        db.close()

    # 如果没有需要下载的数据，提前结束
    if total_count == 0:
        logger.info("没有需要下载的数据，任务结束")
        return

    # 步骤8: 根据 max_workers 分配任务范围
    logger.info("步骤8开始: 分配任务范围...")
    tasks = split_tasks(total_count, max_workers, start_index=0)
    logger.info("步骤8完成: 任务分配完成")
    logger.info("  - 总数据条数: %d", total_count)
    logger.info("  - 任务分配: %d 个任务", len(tasks))
    for i, (start, end) in enumerate(tasks, 1):
        logger.info(format_task_range(i, start, end, end - start + 1))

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

    # 步骤9: 运行多线程任务，使用 tqdm 展示实时进度
    logger.info("步骤9开始: 执行多线程下载任务")
    logger.info(format_download_start(total_count, max_workers))
    logger.info("-" * 60)
    trials_pbar = tqdm(total=total_count, desc=APP_NAME, unit="页")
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
                trials_pbar,
            )
            for start, end, thread_id, _, _, _, _, _, _ in thread_args
        ]
        results = run(
            download_config=download_config,
            logger=logger,
            thread_args=thread_args_with_pbar,
            max_workers=max_workers,
            trials_pbar=trials_pbar,
        )
    except KeyboardInterrupt:
        logger.warning("下载任务被用户中断")
        raise SystemExit("用户中断下载任务")
    except SystemExit:
        logger.warning("下载任务被中断")
        raise
    finally:
        trials_pbar.close()

    # 步骤10: 汇总统计结果
    logger.info("步骤10开始: 汇总统计结果")
    total_success = sum(
        r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_processed = sum(
        r.get(RESULT_KEY_TOTAL_PROCESSED, 0) for r in results if isinstance(r, dict)
    )
    logger.info("步骤10完成: 统计结果汇总完成")
    logger.info("  - 总处理: %d", total_processed)
    logger.info("  - 成功: %d", total_success)
    logger.info("  - 失败: %d", total_error)
    logger.info("-" * 60)

    logger.info("步骤9完成: 多线程下载任务执行完成")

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

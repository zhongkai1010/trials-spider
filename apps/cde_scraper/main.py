import os
from threading import Lock
from pathlib import Path

from tqdm import tqdm

from utils.config import load_config, build_config
from utils.log import (
    restore_handlers_from_config,
    setup_logger_from_config,
    remove_console_handlers,
)
from utils.constants import APP_NAME
from run import run


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行步骤：
    1. 读取配置文件
    2. 初始化日志对象
    3. 读取线程配置
    4. 调用运行逻辑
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

    # 步骤4: 使用统一的 build_config() 函数解析所有配置（包含配置验证）
    try:
        scraper_config = build_config(config, config_path)
        logger.info("步骤4完成: 配置参数解析完成")
    except ValueError as exc:
        logger.error("配置验证失败:")
        logger.error(str(exc))
        logger.error("=" * 60)
        return

    max_workers = scraper_config.get("max_workers", 5)
    max_page = scraper_config.get("max_page", 1000)
    logger.info(f"线程池配置: max_workers = {max_workers}")
    logger.info(f"任务总量配置: max_page = {max_page}")

    # 仅保留文件日志，将控制台日志移除，保证终端只显示 tqdm 进度条
    remove_console_handlers(logger)

    # 步骤6: 运行多线程任务（按范围分配给每个线程），使用 tqdm 展示实时进度
    logger.info("开始执行多线程任务，按范围分配给各线程")
    pbar = tqdm(total=max_page, desc=APP_NAME, unit="页")
    pbar_lock = Lock()
    try:
        run(
            max_workers=max_workers,
            max_page=max_page,
            scraper_config=scraper_config,
            logger=logger,
            pages_pbar=pbar,
            pbar_lock=pbar_lock,
        )
    finally:
        pbar.close()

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

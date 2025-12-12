import logging
import os
import sys
from pathlib import Path
from threading import Lock

from tqdm import tqdm

from run import run
from utils.config import build_config, load_config
from utils.constants import APP_NAME
from utils.log import restore_handlers_from_config, setup_logger_from_config


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行流程：
    1. 获取配置文件路径
    2. 读取配置文件
    3. 初始化日志系统
    4. 解析配置参数
    5. 提取并验证配置参数
    6. 创建进度条
    7. 执行多线程任务
    8. 恢复日志处理器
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
    try:
        scraper_config = build_config(config, config_path)
        logger.info("步骤4完成: 配置参数解析完成")
    except ValueError as exc:
        logger.error("步骤4失败: 配置验证失败")
        logger.error(str(exc))
        logger.error("=" * 60)
        return

    # 步骤5: 提取并验证配置参数
    max_workers = scraper_config.get("max_workers", 5)
    max_page = scraper_config.get("max_page", 1000)
    logger.info("步骤5完成: 配置参数提取完成")
    logger.info("  - 线程池配置: max_workers = %d", max_workers)
    logger.info("  - 任务总量配置: max_page = %d", max_page)

    # 步骤6: 创建进度条
    logger.info("步骤6完成: 进度条创建完成，总页数 = %d", max_page)
    pbar = tqdm(total=max_page, desc=APP_NAME, unit="页")
    pbar_lock = Lock()

    # 步骤7: 执行多线程任务（按范围分配给每个线程），使用 tqdm 展示实时进度
    logger.info("步骤7开始: 执行多线程任务...")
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
    logger.info("步骤7完成: 多线程任务执行完成")

    # 步骤8: 恢复日志处理器
    restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("步骤8完成: 日志处理器恢复完成")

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

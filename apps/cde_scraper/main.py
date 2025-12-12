import os
import sys
from pathlib import Path
from threading import Lock

from tqdm import tqdm

# 将项目根目录加入 sys.path，便于导入 common 包
# 统一在入口文件处理，避免在子模块中重复插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.log import restore_handlers_from_config, setup_logger_from_config  # type: ignore

from run import run
from utils.config import build_config, load_config
from utils.constants import APP_NAME


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行流程：
    1. 读取配置文件并初始化日志系统
    2. 解析配置参数
    3. 创建进度条
    4. 执行多线程任务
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
    try:
        scraper_config = build_config(config, config_path)
        max_workers = scraper_config.get("max_workers", 5)
        max_page = scraper_config.get("max_page", 1000)
        logger.info(
            "步骤2: 配置参数解析，线程数 = %d，总页数 = %d", max_workers, max_page
        )
    except ValueError as exc:
        logger.error("步骤2失败: 配置验证失败")
        logger.error(str(exc))
        logger.error("=" * 60)
        return

    # 步骤3: 创建进度条
    pbar = tqdm(total=max_page, desc=APP_NAME, unit="页")
    pbar_lock = Lock()
    logger.info("步骤3: 进度条创建，总页数 = %d", max_page)

    # 步骤4: 执行多线程任务
    try:
        run(
            max_workers=max_workers,
            max_page=max_page,
            scraper_config=scraper_config,
            logger=logger,
            pages_pbar=pbar,
            pbar_lock=pbar_lock,
        )
        processed_count = pbar.n
        logger.info(
            "步骤4: 多线程任务执行，处理页数 = %d/%d", processed_count, max_page
        )
    finally:
        pbar.close()

    # 恢复日志处理器（不算步骤）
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
        # 强制立即退出进程，避免被阻塞的非守护线程拖住
        os._exit(1)

"""CHICTR 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。

主要功能：
1. 加载和验证配置文件
2. 初始化日志系统
3. 依次执行抓取、下载、解析任务

使用示例：
    python run.py

详细文档请参考：docs/18、CHICTR数据抓取项目使用文档.md
"""

import os
import sys
from pathlib import Path

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.log import setup_logger_from_config

from spiders.ctr.config import ConfigManager
from spiders.ctr.download.run import run as download_run
from spiders.ctr.parser.run import run as parser_run
from spiders.ctr.scraper.run import run as scraper_run


def _run(config_manager: ConfigManager):
    """执行抓取、下载和解析任务

    按照顺序执行三个主要任务：
    1. 抓取任务（Scraper）：从网站抓取列表数据
    2. 下载任务（Download）：下载详情页面 HTML
    3. 解析任务（Parser）：解析 HTML 文件并提取数据

    每个任务都会检查配置中的 enabled 标志，如果禁用则跳过。

    Args:
        config_manager: 配置管理器实例，必须已调用 load() 方法加载配置

    Raises:
        SystemExit: 如果收到退出信号（包括 KeyboardInterrupt 转换后的），会抛出 SystemExit 以优雅退出
        RuntimeError: 如果配置验证失败，会记录错误并返回，不会抛出异常
    """
    logger = logging.getLogger(__name__)

    # 验证所有配置
    valid, error_msg = config_manager.validate()
    if not valid:
        logger.error(f"配置验证失败: {error_msg}")
        return

    # 获取完整配置
    full_config = config_manager.get_full_config()

    try:
        # 执行抓取任务
        logger.info("=" * 60)
        logger.info("开始执行抓取任务")
        logger.info("=" * 60)
        scraper_run(full_config)

        # 执行下载任务
        logger.info("=" * 60)
        logger.info("开始执行下载任务")
        logger.info("=" * 60)
        download_run(full_config)

        # 执行解析任务
        logger.info("=" * 60)
        logger.info("开始执行解析任务")
        logger.info("=" * 60)
        parser_run(full_config)

        # 任务完成
        logger.info("=" * 60)
        logger.info("所有任务执行完成")
        logger.info("=" * 60)
    except KeyboardInterrupt:
        # 捕获 KeyboardInterrupt 并重新抛出为 SystemExit
        raise SystemExit("用户中断程序")
    except SystemExit:
        # 重新抛出 SystemExit，让主函数处理
        raise


def main():
    """主函数

    程序入口点，负责：
    1. 创建配置管理器并加载配置文件
    2. 初始化主入口日志记录器
    3. 验证配置有效性
    4. 执行抓取、下载、解析任务（各模块会自行初始化日志）

    配置文件位置：spiders/ctr/config.ini

    异常处理：
    - 配置文件加载失败：打印错误信息并退出
    - 配置验证失败：记录错误日志并退出
    - 用户中断（Ctrl+C）：记录警告日志并优雅退出

    示例：
        # 直接运行
        python run.py

        # 或在代码中调用
        from spiders.ctr.run import main
        main()
    """
    try:
        # 步骤1: 创建配置管理器并加载配置
        config_path = Path(__file__).parent / "config.ini"
        config_manager = ConfigManager(config_path)

        if not config_manager.load():
            print("[错误] 配置文件加载失败，程序退出")
            return

        # 步骤2: 获取完整配置字典
        full_config = config_manager.get_full_config()

        # 步骤3: 初始化主入口 logger
        log_config = full_config.get("log", {})
        log_dir = log_config.get("log_dir")
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.run",
            default_log_filename="run.log",
            default_log_dir=log_dir,
        )

        # 执行任务
        _run(config_manager)

    except KeyboardInterrupt:
        logger = logging.getLogger(__name__)
        logger.warning("CTR 数据抓取程序退出: 用户中断程序")
        sys.exit(0)
    except SystemExit as e:
        logger = logging.getLogger(__name__)
        # 如果 SystemExit 有消息，记录日志；否则只退出
        if str(e):
            logger.warning(f"CTR 数据抓取程序退出: {e}")
        sys.exit(0 if not str(e) else 1)


if __name__ == "__main__":
    main()

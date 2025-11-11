"""CDE 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。
"""

import os
import sys
from pathlib import Path
from typing import Dict

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.log import setup_logger_from_config

from spiders.cde.config import load_and_validate_config
from spiders.cde.parser.run import run as parser_run
from spiders.cde.scraper.run import run as scraper_run

# isort: on


def _run(full_config: Dict):
    """执行抓取、解析和存储任务

    按照顺序执行两个主要任务：
    1. 抓取任务（Scraper）：从网站抓取详情页面 HTML
    2. 解析任务（Parser）：解析 HTML 文件并提取数据

    每个任务都会检查配置中的 enabled 标志，如果禁用则跳过。

    Args:
        full_config: 完整配置字典

    Raises:
        SystemExit: 如果收到退出信号（包括 KeyboardInterrupt 转换后的），会抛出 SystemExit 以优雅退出
    """
    logger = logging.getLogger(__name__)

    try:
        # 1. 调用抓取程序，传入配置信息（enabled 判断在 scraper/run.py 中）
        logger.info("=" * 60)
        logger.info("开始执行抓取任务")
        logger.info("=" * 60)
        # TODO[ENT-1 CLI 覆盖参数]: 入口支持命令行覆盖页码/并发/限流/仅抓取或仅解析
        # TODO[ENT-2 优雅退出]: 在子模块返回统计后统一汇总，并在 SystemExit/KeyboardInterrupt 场景打印对账摘要
        scraper_run(full_config)

        # 2. 调用解析程序，传入配置信息（enabled 判断在 parser/run.py 中）
        # 解析程序会直接写入数据库，不再需要单独的存储程序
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
    1. 加载和验证配置文件
    2. 初始化主入口日志记录器
    3. 执行抓取、解析任务（各模块会自行初始化日志）

    配置文件位置：spiders/cde/config.ini

    配置字典包含以下字段（按顺序）：
        - log: 日志配置字典
        - scraper: 抓取器配置字典（包含浏览器配置）
        - parser: 解析配置字典（包含 SQLite 数据库配置）

    异常处理：
    - 配置文件加载失败：打印错误信息并退出
    - 配置验证失败：记录错误日志并退出
    - 用户中断（Ctrl+C）：记录警告日志并优雅退出

    示例：
        # 直接运行
        python run.py

        # 或在代码中调用
        from spiders.cde.run import main
        main()
    """
    try:
        # 步骤1: 获取配置文件路径并加载配置
        config_path = Path(__file__).parent / "config.ini"
        print(f"加载配置文件: {config_path}")
        success, full_config, error_msg = load_and_validate_config(config_path)
        if not success:
            print(f"[错误] {error_msg}")
            return

        # 步骤2: 初始化日志（统一在入口处初始化所有模块的 logger）
        log_config = full_config.get("log", {})
        log_dir = log_config.get("log_dir")

        # 初始化主入口 logger
        setup_logger_from_config(
            config=full_config,
            logger_name=__name__,
            default_log_filename="run.log",
            default_log_dir=log_dir,
        )

        # 初始化抓取模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.cde.scraper.run",
            default_log_filename="scraper.log",
            default_log_dir=log_dir,
        )

        # 初始化抓取任务模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.cde.scraper.task",
            default_log_filename="scraper.log",
            default_log_dir=log_dir,
        )

        # 初始化解析模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.cde.parser.run",
            default_log_filename="parser.log",
            default_log_dir=log_dir,
        )

        # 初始化解析任务模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.cde.parser.task",
            default_log_filename="parser.log",
            default_log_dir=log_dir,
        )

        # 步骤3: 执行任务
        _run(full_config)

    except KeyboardInterrupt:
        logger = logging.getLogger(__name__)
        logger.warning("CDE 数据抓取程序退出: 用户中断程序")
        sys.exit(0)
    except SystemExit as e:
        logger = logging.getLogger(__name__)
        # 如果 SystemExit 有消息，记录日志；否则只退出
        if str(e):
            logger.warning(f"CDE 数据抓取程序退出: {e}")
        sys.exit(0 if not str(e) else 1)


if __name__ == "__main__":
    main()

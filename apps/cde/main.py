"""
CDE 临床试验数据采集

执行流程：
1. 读取配置文件并初始化日志系统
2. 调用 run 执行数据抓取任务
3. 调用 run 执行数据解析任务
"""

import os
import sys
from pathlib import Path

from common.config import load_config
from common.log import setup_logger_from_config
from constants import APP_NAME
from workers.parser import run as run_parser
from workers.scraper import run as run_scraper


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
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

    # 步骤2: 调用 run 执行数据抓取任务
    logger.info("=" * 60)
    result = run_scraper(logger, config)
    logger.info(
        "抓取结果: 状态=%s, 总数=%d, 成功=%d, 跳过=%d, 失败=%d",
        "成功" if result.get("ok") else "异常",
        result.get("total", 0),
        result.get("inserted", 0),
        result.get("skipped", 0),
        result.get("error", 0),
    )

    # 步骤3: 调用 run_parser 执行数据解析任务
    logger.info("=" * 60)
    result_parser = run_parser(logger, config)
    logger.info(
        "解析结果: 状态=%s, 总数=%d, 成功=%d, 跳过=%d, 失败=%d",
        "成功" if result_parser.get("ok") else "异常",
        result_parser.get("total", 0),
        result_parser.get("inserted", 0),
        result_parser.get("skipped", 0),
        result_parser.get("error", 0),
    )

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

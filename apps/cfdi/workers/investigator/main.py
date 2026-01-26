"""CFDI 研究者数据同步 worker 单独运行入口

功能说明：
- 加载配置文件（config.ini）
- 初始化日志系统
- 调用 run 函数执行研究者数据同步任务
- 处理执行结果并记录详细日志
- 处理用户中断（KeyboardInterrupt）和其他异常

单独运行方式：
1. 在 apps/cfdi 目录下执行：
   - python -m workers.investigator
   - python -m workers.investigator.main

注意事项：
- 确保配置文件存在且配置正确
- 确保数据库有足够的读写权限
- 执行过程中可按 Ctrl+C 中断任务
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME

from common.config import load_config
from common.log import log_worker_result, log_worker_start, setup_logger_from_config

from .run import run


def main() -> None:
    """主函数：执行研究者数据同步任务的入口点

    执行流程：
    1. 加载配置文件并处理异常
    2. 初始化日志系统
    3. 记录任务开始日志和配置信息
    4. 执行研究者数据同步任务
    5. 解析并记录执行结果
    6. 处理用户中断和其他异常
    """
    # 步骤1: 加载配置文件
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    try:
        config = load_config(config_path)
        print(f"配置文件加载成功: {config_path}")
    except FileNotFoundError as exc:
        print(f"错误: 配置文件不存在 - {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"错误: 配置文件加载失败 - {exc}")
        sys.exit(1)

    # 步骤2: 初始化日志系统
    task_name = config.get("investigator", "name", fallback="研究者数据同步")
    app_name = f"{APP_NAME}-{task_name}"

    # 从 worker 配置节点读取 log_filename（如果存在）
    worker_log_filename = config.get("investigator", "log_filename", fallback=None)
    if worker_log_filename:
        worker_log_filename = worker_log_filename.strip()
        if not worker_log_filename:
            worker_log_filename = None

    logger = setup_logger_from_config(config, app_name, log_filename_override=worker_log_filename)

    # 步骤3: 记录任务开始日志
    log_worker_start(logger, app_name, config_path)

    # 步骤4-6: 执行研究者数据同步任务并记录结果
    try:
        logger.info("开始执行研究者数据同步任务...")
        result: Dict[str, Any] = run(logger, config, init_database=True)
        log_worker_result(logger, app_name, result)

    except KeyboardInterrupt:
        # 处理用户中断
        logger.warning("收到用户中断信号（Ctrl+C）")
        sys.stderr.write("\n程序被用户中断\n")
        os._exit(1)
    except Exception as exc:
        # 处理其他异常
        logger.error(f"执行过程中发生错误: {exc}", exc_info=True)
        sys.stderr.write(f"\n执行错误: {exc}\n")
        sys.exit(1)


if __name__ == "__main__":
    """程序入口点

    当直接运行此文件时，执行 main 函数开始研究者数据同步任务
    """
    main()

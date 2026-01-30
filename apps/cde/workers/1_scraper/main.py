"""CDE 数据抓取 worker 单独运行入口

功能说明：
- 加载配置文件（config.ini）
- 初始化日志系统
- 调用 run 函数执行数据抓取任务
- 处理执行结果并记录详细日志
- 处理用户中断（KeyboardInterrupt）和其他异常

单独运行方式：
1. 在 apps/cde 目录下执行：
   - python -m workers.scraper
   - python -m workers.scraper.main

注意事项：
- 确保配置文件存在且配置正确
- 确保目标目录有足够的读写权限
- 执行过程中可按 Ctrl+C 中断任务
"""

from pathlib import Path

from apps.cde.constants import APP_NAME, FILE_ENCODING
from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行数据抓取任务的入口点

    执行流程：
    1. 确定配置文件路径
    2. 调用 worker_main 函数执行任务
    """
    # 步骤1: 确定配置文件路径
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"

    # 步骤2: 调用 worker_main 函数执行任务
    worker_main(
        section="scraper",
        config_path=config_path,
        run_func=run,
        desc=APP_NAME,
        encoding=FILE_ENCODING,
    )


if __name__ == "__main__":
    """程序入口点
    
    当直接运行此文件时，执行 main 函数开始数据抓取任务
    """
    main()

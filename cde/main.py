"""CDE 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。
"""

import os
import sys
from pathlib import Path

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from cde.config import load_and_validate_config
from cde.parser.run import run as parser_run
from cde.scraper.run import run as scraper_run
from cde.store.run import run as store_run

# isort: on


def main():
    """主函数

    读取配置文件，验证配置信息，并将配置传递给抓取程序执行。
    """
    # 获取配置文件路径
    current_dir = Path(__file__).parent
    config_path = current_dir / "config.ini"

    # 加载并验证配置
    print(f"加载配置文件: {config_path}")
    success, config_dict, error_msg = load_and_validate_config(config_path)
    if not success:
        print(f"[错误] {error_msg}")
        return

    # 执行任务流程
    # 1. 调用抓取程序，传入配置信息
    print("\n=== 开始数据抓取 ===")
    scraper_run(config_dict)
    print("=== 数据抓取完成 ===\n")

    # 2. 调用解析程序，传入配置信息
    print("=== 开始数据解析 ===")
    parser_run(config_dict)
    print("=== 数据解析完成 ===\n")

    # 3. 调用存储程序，传入配置信息
    print("=== 开始数据存储 ===")
    store_run(config_dict)
    print("=== 数据存储完成 ===\n")


if __name__ == "__main__":
    main()

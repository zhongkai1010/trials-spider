"""CDE 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。
"""

import os
import sys
from pathlib import Path

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from spiders.cde.config import load_and_validate_config
from spiders.cde.parser.run import run as parser_run
from spiders.cde.scraper.run import run as scraper_run
from spiders.cde.store.run import run as store_run

# isort: on

# 打印分隔符配置
SEPARATOR_LENGTH = 20  # 等号的数量


def print_section(title: str, is_start: bool = True):
    """
    打印统一格式的章节标题

    Args:
        title: 标题文本
        is_start: True表示开始，False表示完成
    """
    separator = "=" * SEPARATOR_LENGTH
    if is_start:
        print(f"\n{separator} {title} {separator}")
    else:
        print(f"{separator} {title} {separator}\n")


def main():
    """主函数

    读取配置文件，验证配置信息，并将配置传递给各个任务模块执行。

    配置字典包含以下字段（按顺序）：
        - scraper: 抓取器配置字典（包含浏览器配置）
        - parser: 解析配置字典
        - store: 存储配置字典（包含 SQLite 配置）
    """
    # 获取配置文件路径（配置文件在 spiders/cde/ 目录下）
    project_root = Path(__file__).parent.parent
    config_path = project_root / "spiders" / "cde" / "config.ini"

    # 加载并验证配置
    print(f"加载配置文件: {config_path}")
    success, full_config, error_msg = load_and_validate_config(config_path)
    if not success:
        print(f"[错误] {error_msg}")
        return

    # 执行任务流程
    # 1. 调用抓取程序，传入配置信息
    scraper_config = full_config.get("scraper", {})
    if scraper_config.get("enabled", True):
        print_section("开始数据抓取", is_start=True)
        scraper_run(full_config)
        print_section("数据抓取完成", is_start=False)
    else:
        print("抓取任务已禁用，跳过数据抓取步骤")

    # 2. 调用解析程序，传入配置信息
    parser_config = full_config.get("parser", {})
    if parser_config.get("enabled", True):
        print_section("开始数据解析", is_start=True)
        parser_run(full_config)
        print_section("数据解析完成", is_start=False)
    else:
        print("解析任务已禁用，跳过数据解析步骤")

    # 3. 调用存储程序，传入配置信息
    store_config = full_config.get("store", {})
    if store_config.get("enabled", True):
        print_section("开始数据存储", is_start=True)
        store_run(full_config)
        print_section("数据存储完成", is_start=False)
    else:
        print("存储任务已禁用，跳过数据存储步骤")


if __name__ == "__main__":
    main()


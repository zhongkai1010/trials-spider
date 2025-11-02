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
    print_section("开始数据抓取", is_start=True)
    scraper_run(config_dict)
    print_section("数据抓取完成", is_start=False)

    # 2. 调用解析程序，传入配置信息
    print_section("开始数据解析", is_start=True)
    parser_run(config_dict)
    print_section("数据解析完成", is_start=False)

    # 3. 调用存储程序，传入配置信息
    print_section("开始数据存储", is_start=True)
    store_run(config_dict)
    print_section("数据存储完成", is_start=False)


if __name__ == "__main__":
    main()

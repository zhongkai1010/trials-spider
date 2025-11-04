"""CHICTR 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。
"""

import os
import sys
from pathlib import Path

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from spiders.ctr.config import load_and_validate_config
from spiders.ctr.download.run import run as download_run
from spiders.ctr.scraper.run import run as scraper_run


def main():
    """主函数

    读取配置文件，验证配置信息，并将配置传递给抓取任务模块执行。
    """
    # 获取配置文件路径（配置文件在 spiders/ctr/ 目录下）
    project_root = Path(__file__).parent.parent
    config_path = project_root / "spiders" / "ctr" / "config.ini"

    # 加载并验证配置
    print(f"加载配置文件: {config_path}")
    success, full_config, error_msg = load_and_validate_config(config_path)
    if not success:
        print(f"[错误] {error_msg}")
        return

    # 执行抓取任务
    scraper_config = full_config.get("scraper", {})
    if scraper_config.get("enabled", True):
        print("\n=== 开始数据抓取 ===")
        scraper_run(full_config)
        print("\n=== 数据抓取完成 ===\n")
    else:
        print("抓取任务已禁用，跳过数据抓取步骤")

    # 执行下载任务
    download_config = full_config.get("download", {})
    if download_config.get("enabled", True):
        print("\n=== 开始页面下载 ===")
        download_run(full_config)
        print("\n=== 页面下载完成 ===\n")
    else:
        print("下载任务已禁用，跳过页面下载步骤")


if __name__ == "__main__":
    main()

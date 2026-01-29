import os
from common.worker import worker_main
from pathlib import Path


def test_worker_main():
    # 获取脚本所在目录的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # 构建配置文件的绝对路径
    config_path = os.path.join(script_dir, "config.ini")

    worker_main(Path(config_path), "scraper", "药物临床试验登记与信息公示平台 - 数据采集")


if __name__ == "__main__":
    test_worker_main()

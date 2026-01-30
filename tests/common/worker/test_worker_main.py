import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from common.worker import worker_main


def run_func(section: str, config: Dict[str, Dict[str, Any]], logger: Optional[logging.Logger]) -> Dict[str, Any]:
    print(f"section: {section}")
    print(f"config: {config}")
    print(f"logger: {logger}")
    return {"ok": True, "total": 100, "inserted": 100, "skipped": 0, "error": 0}


def test_worker_main():
    # 获取脚本所在目录的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # 构建配置文件的绝对路径
    config_path = os.path.join(script_dir, "config.ini")

    worker_main(Path(config_path), "scraper", run_func, "药物临床试验登记与信息公示平台 - 数据采集")


if __name__ == "__main__":
    test_worker_main()

"""CFDI 数据抓取 worker 单独运行入口

单独运行方式：在 apps/cfdi 目录下执行 python -m workers.scraper 或 python -m workers.scraper.main
"""

from pathlib import Path

from common.worker import worker_main
from constants import APP_NAME

from .run import run


def main() -> None:
    """主函数：执行数据抓取任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="scraper",
        config_path=config_path,
        run_func=run,
        desc=APP_NAME,
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

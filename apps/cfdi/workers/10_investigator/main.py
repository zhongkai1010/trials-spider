"""CFDI 研究者数据同步 worker 单独运行入口

单独运行方式：在 apps/cfdi 目录下执行 python -m workers.investigator 或 python -m workers.investigator.main
"""

from pathlib import Path

from common.worker import worker_main
from constants import APP_NAME

from .run import run


def main() -> None:
    """主函数：执行研究者数据同步任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="investigator",
        config_path=config_path,
        run_func=run,
        desc=APP_NAME,
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

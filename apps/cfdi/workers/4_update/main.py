"""CFDI 数据更新 worker 单独运行入口

单独运行方式：在 apps/cfdi 目录下执行 python -m workers.update 或 python -m workers.update.main
"""

from pathlib import Path

from common.worker import worker_main
from constants import UPDATE_SECTION

from .run import run


def main() -> None:
    """主函数：执行数据更新任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section=UPDATE_SECTION,
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

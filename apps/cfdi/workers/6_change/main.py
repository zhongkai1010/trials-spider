"""CFDI 机构变更比较 worker 单独运行入口

单独运行方式：在 apps/cfdi 目录下执行 python -m workers.change 或 python -m workers.change.main
"""

from pathlib import Path

from common.worker import worker_main
from constants import CHANGE_SECTION

from .run import run


def main() -> None:
    """主函数：执行机构变更比较任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section=CHANGE_SECTION,
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

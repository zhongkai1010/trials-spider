"""CFDI 注销记录检测 worker 单独运行入口

单独运行方式：在 apps/cfdi 目录下执行 python -m workers.unregister 或 python -m workers.unregister.main
"""

from pathlib import Path

from common.worker import worker_main
from constants import UNREGISTER_SECTION

from .run import run


def main() -> None:
    """主函数：执行注销记录检测任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section=UNREGISTER_SECTION,
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

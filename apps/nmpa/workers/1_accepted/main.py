"""NMPA 受理品种目录抓取 worker 单独运行入口。

单独运行方式：在 apps/nmpa 目录下执行
python -m workers.accepted 或 python -m workers.accepted.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行受理品种目录抓取任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="accepted",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

"""NMPA 沟通交流 worker 单独运行入口。"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """单独运行沟通交流 worker：加载 config.ini 并调用 ``worker_main``。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(section="consultation", config_path=config_path, run_func=run)


if __name__ == "__main__":
    main()

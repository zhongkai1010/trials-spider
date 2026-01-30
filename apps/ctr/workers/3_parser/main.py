"""CTR 数据解析 worker 单独运行入口。"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(config_path=config_path, section="parser", run_func=run, desc="数据解析", encoding="utf-8")


if __name__ == "__main__":
    main()

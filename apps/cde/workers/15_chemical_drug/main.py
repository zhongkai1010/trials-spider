"""NMPA 药品目录 worker 单独运行入口。"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(section="chemical_drug", config_path=config_path, run_func=run)


if __name__ == "__main__":
    main()

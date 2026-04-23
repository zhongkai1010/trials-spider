"""标准研究者信息基础数据 worker 单独运行入口.

单独运行方式：在 apps/investigator 目录下执行
python -m workers.1_standard 或 python -m workers.1_standard.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行标准研究者信息基础数据任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="standard",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

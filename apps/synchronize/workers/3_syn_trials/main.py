"""trials-spider 核心数据同步 worker 单独运行入口."""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行 trials-spider 核心数据同步任务的入口点."""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="syn_trials",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

"""CTR 研究者信息清理与映射 worker 单独运行入口.

单独运行方式：在 apps/investigator 目录下执行
python -m workers.3_ctr 或 python -m workers.3_ctr.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行 CTR 研究者信息清理与映射任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="ctr",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

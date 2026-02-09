"""机构名称清理与映射 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.4_cleansing 或 python -m workers.4_cleansing.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行机构名称清理与映射任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="cn_pure_cleansing",
        config_path=config_path,
        run_func=run,
        desc="机构名称清理与映射",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

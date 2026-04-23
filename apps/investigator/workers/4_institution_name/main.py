"""机构名称规范化 worker 单独运行入口.

单独运行方式：在 apps/investigator 目录下执行
python -m workers.4_institution_name 或 python -m workers.4_institution_name.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行机构名称规范化任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="institution_name",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

"""中文机构 API worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.13_cn_api 或 python -m workers.13_cn_api.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行中文机构 API 任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="cn_api",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()


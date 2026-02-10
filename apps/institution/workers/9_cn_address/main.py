"""中文地址处理 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.9_cn_address 或 python -m workers.9_cn_address.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行中文地址处理任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="9_cn_address",
        config_path=config_path,
        run_func=run,
        desc="中文地址处理",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

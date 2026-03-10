"""中文地址解析 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.cn_baidu_baike 或 python -m workers.cn_baidu_baike.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行百度百科机构名称解析任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="cn_baidu_baike",
        config_path=config_path,
        run_func=run,
    )


if __name__ == "__main__":
    main()

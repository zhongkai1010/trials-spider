"""ChiCTR 历史版本列表解析 worker 单独运行入口。

单独运行方式：在 apps/chictr 目录下执行
python -m workers.change_scraper 或 python -m workers.change_scraper.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行历史版本列表解析任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="change_scraper",
        config_path=config_path,
        run_func=run,
        desc="ChiCTR 历史版本列表解析",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()


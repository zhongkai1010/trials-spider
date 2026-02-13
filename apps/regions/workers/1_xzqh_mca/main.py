"""采集全国行政区划信息 worker 单独运行入口."""

from pathlib import Path

from common.worker import worker_main
from constants import APP_NAME

from .run import run


def main() -> None:
    """主函数：执行采集全国行政区划信息任务的入口点."""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="xzqh_mca",
        config_path=config_path,
        run_func=run,
        desc=APP_NAME,
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

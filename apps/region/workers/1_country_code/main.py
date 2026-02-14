"""国家/区划代码 worker 单独运行入口."""

from pathlib import Path

from common.worker import worker_main
from constants import APP_NAME

from .run import run


def main() -> None:
    """主函数：执行国家/区划代码任务的入口点."""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="country_code",
        config_path=config_path,
        run_func=run,
        desc=APP_NAME,
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

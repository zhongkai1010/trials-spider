"""CIDF数据机构名称清理与映射 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.3_cfdi 或 python -m workers.3_cfdi.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行CIDF数据机构名称清理与映射任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        section="cidf",
        config_path=config_path,
        run_func=run,
        desc="CIDF数据机构名称清理与映射",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

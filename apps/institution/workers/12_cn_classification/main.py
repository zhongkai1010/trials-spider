"""中文机构分类 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.12_cn_classification 或 python -m workers.12_cn_classification.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行中文机构分类任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        # 配置文件中的 section 使用别名 "cn_classification"（目录名为 12_cn_classification）
        section="cn_classification",
        config_path=config_path,
        run_func=run,
        desc="中文机构分类",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()


"""无语言名称清洗 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.7_none_lang_cleansing 或 python -m workers.7_none_lang_cleansing.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行无语言名称清洗任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        # 配置文件中的 section 使用别名 "none_lang_cleansing"（目录名为 7_none_lang_cleansing）
        section="none_lang_cleansing",
        config_path=config_path,
        run_func=run,
        desc="无语言名称清洗",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

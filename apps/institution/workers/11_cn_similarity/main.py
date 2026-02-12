"""中文相似度匹配 worker 单独运行入口。

单独运行方式：在 apps/institution 目录下执行
python -m workers.11_cn_similarity 或 python -m workers.11_cn_similarity.main。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    """主函数：执行中文相似度匹配任务的入口点。"""
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(
        # 配置文件中的 section 使用别名 "cn_similarity"（目录名为 11_cn_similarity）
        section="cn_similarity",
        config_path=config_path,
        run_func=run,
        desc="中文相似度匹配",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

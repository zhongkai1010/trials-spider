"""中文相似度匹配 worker 单独运行入口."""

from .run import CnSimilarityWorker


def main() -> None:
    CnSimilarityWorker.main()


if __name__ == "__main__":
    main()

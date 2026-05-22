"""纯英文研究者名称清洗 worker 单独运行入口."""

from .run import EngPureCleansingWorker


def main() -> None:
    EngPureCleansingWorker.main()


if __name__ == "__main__":
    main()

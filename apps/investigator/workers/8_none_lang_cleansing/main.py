"""无语言研究者名称清洗 worker 单独运行入口."""

from .run import NoneLangCleansingWorker


def main() -> None:
    NoneLangCleansingWorker.main()


if __name__ == "__main__":
    main()

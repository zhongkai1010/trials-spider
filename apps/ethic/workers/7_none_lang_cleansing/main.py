"""无语言信息伦理委员会名称清洗 worker 单独运行入口."""

from .run import NoneLangCleansingWorker


def main() -> None:
    NoneLangCleansingWorker.main()


if __name__ == "__main__":
    main()

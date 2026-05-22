"""ChiCTR 详情页解析 worker 单独运行入口."""

from .run import ParserWorker


def main() -> None:
    ParserWorker.main()


if __name__ == "__main__":
    main()

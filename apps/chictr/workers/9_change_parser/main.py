"""ChiCTR 历史版本详情解析 worker 单独运行入口."""

from .run import ChangeParserWorker


def main() -> None:
    ChangeParserWorker.main()


if __name__ == "__main__":
    main()

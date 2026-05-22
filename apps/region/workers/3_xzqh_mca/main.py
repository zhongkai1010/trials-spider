"""采集全国行政区划信息 worker 单独运行入口."""

from .run import XzqhMcaWorker


def main() -> None:
    XzqhMcaWorker.main()


if __name__ == "__main__":
    main()

"""行政区域数据归类 worker 单独运行入口."""

from .run import ClassificationWorker


def main() -> None:
    ClassificationWorker.main()


if __name__ == "__main__":
    main()

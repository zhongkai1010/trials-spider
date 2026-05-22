"""研究者名称分类 worker 单独运行入口."""

from .run import ClassifyWorker


def main() -> None:
    ClassifyWorker.main()


if __name__ == "__main__":
    main()

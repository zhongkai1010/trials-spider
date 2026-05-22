"""补充申请公示 worker 单独运行入口."""

from .run import ReviewSupplementWorker


def main() -> None:
    ReviewSupplementWorker.main()


if __name__ == "__main__":
    main()

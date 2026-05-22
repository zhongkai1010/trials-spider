"""新报品种公示 worker 单独运行入口."""

from .run import ReviewNewWorker


def main() -> None:
    ReviewNewWorker.main()


if __name__ == "__main__":
    main()

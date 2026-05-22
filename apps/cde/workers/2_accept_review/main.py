"""审评进度 worker 单独运行入口."""

from .run import AcceptReviewWorker


def main() -> None:
    AcceptReviewWorker.main()


if __name__ == "__main__":
    main()

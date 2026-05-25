"""受理号时间线聚合 worker 单独运行入口."""

from .run import AcceptTimelineWorker


def main() -> None:
    AcceptTimelineWorker.main()


if __name__ == "__main__":
    main()

"""企业时间线聚合 worker 单独运行入口."""

from .run import CompanyTimelineWorker


def main() -> None:
    CompanyTimelineWorker.main()


if __name__ == "__main__":
    main()

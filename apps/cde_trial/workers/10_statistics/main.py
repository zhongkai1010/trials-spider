"""statistics standalone entry."""

from .run import StatisticsWorker


def main() -> None:
    StatisticsWorker.main()


if __name__ == "__main__":
    main()

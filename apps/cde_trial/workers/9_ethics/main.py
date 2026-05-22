"""ethics standalone entry."""

from .run import EthicsWorker


def main() -> None:
    EthicsWorker.main()


if __name__ == "__main__":
    main()

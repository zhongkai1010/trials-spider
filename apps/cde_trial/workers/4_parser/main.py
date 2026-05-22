"""parser standalone entry."""

from .run import ParserWorker


def main() -> None:
    ParserWorker.main()


if __name__ == "__main__":
    main()

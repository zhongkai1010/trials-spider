"""drug standalone entry."""

from .run import DrugWorker


def main() -> None:
    DrugWorker.main()


if __name__ == "__main__":
    main()

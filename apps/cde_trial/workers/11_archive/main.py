"""archive standalone entry."""

from .run import ArchiveWorker


def main() -> None:
    ArchiveWorker.main()


if __name__ == "__main__":
    main()

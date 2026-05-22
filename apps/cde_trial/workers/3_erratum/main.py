"""erratum standalone entry."""

from .run import ErratumWorker


def main() -> None:
    ErratumWorker.main()


if __name__ == "__main__":
    main()

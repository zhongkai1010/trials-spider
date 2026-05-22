"""sponsor standalone entry."""

from .run import SponsorWorker


def main() -> None:
    SponsorWorker.main()


if __name__ == "__main__":
    main()

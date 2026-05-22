"""scraper standalone entry."""

from .run import ScraperWorker


def main() -> None:
    ScraperWorker.main()


if __name__ == "__main__":
    main()

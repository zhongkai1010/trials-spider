"""investigator standalone entry."""

from .run import InvestigatorWorker


def main() -> None:
    InvestigatorWorker.main()


if __name__ == "__main__":
    main()

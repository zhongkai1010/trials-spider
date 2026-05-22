"""unregister standalone entry."""

from .run import UnregisterWorker


def main() -> None:
    UnregisterWorker.main()


if __name__ == "__main__":
    main()

"""CDE 受理数据同步 worker 单独运行入口."""

from .run import SynCDEWorker


def main() -> None:
    SynCDEWorker.main()


if __name__ == "__main__":
    main()

"""采集区划信息 worker 单独运行入口."""

from .run import DmfwMcaWorker


def main() -> None:
    DmfwMcaWorker.main()


if __name__ == "__main__":
    main()

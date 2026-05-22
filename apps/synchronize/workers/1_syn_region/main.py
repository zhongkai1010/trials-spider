"""区域数据同步 worker 单独运行入口。"""

from .run import SynRegionWorker


def main() -> None:
    SynRegionWorker.main()


if __name__ == "__main__":
    main()

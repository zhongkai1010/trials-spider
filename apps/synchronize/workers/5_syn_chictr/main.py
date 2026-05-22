"""ChiCTR 数据同步 worker 单独运行入口。"""

from .run import SynChictrWorker


def main() -> None:
    SynChictrWorker.main()


if __name__ == "__main__":
    main()

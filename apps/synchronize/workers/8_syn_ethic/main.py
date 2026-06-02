"""伦理委员会数据同步 worker 单独运行入口。"""

from .run import SynEthicWorker


def main() -> None:
    SynEthicWorker.main()


if __name__ == "__main__":
    main()

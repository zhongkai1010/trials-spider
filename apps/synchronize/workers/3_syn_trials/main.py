"""trials-spider 核心数据同步 worker 单独运行入口。"""

from .run import SynTrialsWorker


def main() -> None:
    SynTrialsWorker.main()


if __name__ == "__main__":
    main()

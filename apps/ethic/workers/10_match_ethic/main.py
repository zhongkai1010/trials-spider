"""伦理委员会间匹配 worker 单独运行入口."""

from .run import MatchEthicWorker


def main() -> None:
    MatchEthicWorker.main()


if __name__ == "__main__":
    main()

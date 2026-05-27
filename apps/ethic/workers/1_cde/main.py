"""CDE伦理委员会名称收集 worker 单独运行入口."""

from .run import CdeEthicWorker


def main() -> None:
    CdeEthicWorker.main()


if __name__ == "__main__":
    main()

"""ChiCTR 伦理委员会信息解析 worker 单独运行入口."""

from .run import EthicsWorker


def main() -> None:
    EthicsWorker.main()


if __name__ == "__main__":
    main()

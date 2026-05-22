"""NMPA 上市药品 worker 单独运行入口。"""

from .run import MarketWorker


def main() -> None:
    MarketWorker.main()


if __name__ == "__main__":
    main()

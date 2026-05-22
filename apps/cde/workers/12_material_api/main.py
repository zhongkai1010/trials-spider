"""NMPA 原料药登记 worker 单独运行入口。"""

from .run import MaterialApiWorker


def main() -> None:
    MaterialApiWorker.main()


if __name__ == "__main__":
    main()

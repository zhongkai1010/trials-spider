"""NMPA 临床试验默示许可 worker 单独运行入口。"""

from .run import DefaultWorker


def main() -> None:
    DefaultWorker.main()


if __name__ == "__main__":
    main()

"""CFDI 数据同步 worker 单独运行入口。"""

from .run import SynCFDIWorker


def main() -> None:
    SynCFDIWorker.main()


if __name__ == "__main__":
    main()

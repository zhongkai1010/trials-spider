"""CDE Trial 数据同步 worker 单独运行入口。"""

from .run import SynCDETrialWorker


def main() -> None:
    SynCDETrialWorker.main()


if __name__ == "__main__":
    main()

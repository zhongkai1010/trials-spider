"""企业标准数据同步 worker 单独运行入口."""

from .run import SynCompanyWorker


def main() -> None:
    SynCompanyWorker.main()


if __name__ == "__main__":
    main()

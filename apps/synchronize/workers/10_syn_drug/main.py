"""药品标准数据同步 worker 单独运行入口."""

from .run import SynDrugWorker


def main() -> None:
    SynDrugWorker.main()


if __name__ == "__main__":
    main()

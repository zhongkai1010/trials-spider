"""药包材登记 worker 单独运行入口。"""

from .run import MaterialPackageWorker


def main() -> None:
    MaterialPackageWorker.main()


if __name__ == "__main__":
    main()

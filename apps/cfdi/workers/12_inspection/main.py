"""CFDI 监督检查数据同步 worker 单独运行入口."""

from .run import InspectionWorker


def main() -> None:
    InspectionWorker.main()


if __name__ == "__main__":
    main()

"""CDE数据机构名称清理与映射 worker 单独运行入口."""

from .run import CdeWorker


def main() -> None:
    CdeWorker.main()


if __name__ == "__main__":
    main()

"""标准机构名称基础数据 worker 单独运行入口."""

from .run import StandardWorker


def main() -> None:
    StandardWorker.main()


if __name__ == "__main__":
    main()

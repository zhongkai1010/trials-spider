"""CFDI 数据更新 worker 单独运行入口."""

from .run import UpdateWorker


def main() -> None:
    UpdateWorker.main()


if __name__ == "__main__":
    main()

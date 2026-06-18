"""滚动更新 worker 单独运行入口。"""

from .run import UpdateWorker  # pyright: ignore[reportMissingImports]


def main() -> None:
    UpdateWorker.main()


if __name__ == "__main__":
    main()

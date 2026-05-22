"""附条件批准品种 worker 单独运行入口。"""

from .run import ConditionalWorker


def main() -> None:
    ConditionalWorker.main()


if __name__ == "__main__":
    main()

"""NMPA 优先审评 worker 单独运行入口。"""

from .run import PriorityWorker


def main() -> None:
    PriorityWorker.main()


if __name__ == "__main__":
    main()

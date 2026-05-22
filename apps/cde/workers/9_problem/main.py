"""NMPA 共性问题公示 worker 单独运行入口。"""

from .run import ProblemWorker


def main() -> None:
    ProblemWorker.main()


if __name__ == "__main__":
    main()
